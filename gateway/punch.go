package main

import (
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"
)

const (
	maxBodyBytes = 64 << 10
	maxClockSkew = 5 * time.Minute
	// A device that lost its connection replays buffered punches, so old ones are valid.
	maxPunchAge = 30 * 24 * time.Hour
)

var validMethods = map[string]bool{"biometric": true, "rfid": true, "qr": true}

// Punch is one attendance event as received from a device.
type Punch struct {
	ID         string    `json:"id"`     // set by the gateway; identical for a replayed punch
	Tenant     string    `json:"tenant"` // the company that owns the device, from its token entry
	DeviceID   string    `json:"device_id"`
	BadgeID    string    `json:"badge_id"`
	PunchedAt  time.Time `json:"punched_at"`
	Method     string    `json:"method"`
	ReceivedAt time.Time `json:"received_at"`
}

// Publisher hands accepted punches to the rest of the system (a Redis stream later).
type Publisher interface {
	Publish(ctx context.Context, p Punch) error
}

// Device is who a bearer token belongs to: a device of one company.
type Device struct{ Tenant, ID string }

// DeviceAuth maps a bearer token to the device it belongs to.
type DeviceAuth interface {
	DeviceFor(token string) (Device, bool)
}

// TokenTable is a fixed token to device mapping read from configuration. The device
// registry in the Django app replaces it once that exists.
type TokenTable map[string]string // "company/device" -> token

func (t TokenTable) DeviceFor(token string) (Device, bool) {
	found := ""
	for device, expected := range t {
		// Compare against every entry so timing does not reveal which one matched.
		if subtle.ConstantTimeCompare([]byte(token), []byte(expected)) == 1 {
			found = device
		}
	}
	tenant, id, _ := strings.Cut(found, "/")
	return Device{Tenant: tenant, ID: id}, found != ""
}

// ParseTokenTable reads "company1/device1:token1,company1/device2:token2".
func ParseTokenTable(spec string) (TokenTable, error) {
	table := TokenTable{}
	for _, pair := range strings.Split(spec, ",") {
		pair = strings.TrimSpace(pair)
		if pair == "" {
			continue
		}
		device, token, ok := strings.Cut(pair, ":")
		tenant, id, hasTenant := strings.Cut(device, "/")
		if !ok || !hasTenant || tenant == "" || id == "" || len(token) < 16 {
			return nil, fmt.Errorf("device entry %q must look like company/device:token with a token of at least 16 characters", device)
		}
		table[device] = token
	}
	if len(table) == 0 {
		return nil, errors.New("no device tokens configured")
	}
	return table, nil
}

type Server struct {
	Auth      DeviceAuth
	Publisher Publisher
	Now       func() time.Time
}

func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	mux.HandleFunc("POST /v1/punches", s.handlePunch)
	return mux
}

type punchRequest struct {
	BadgeID   string    `json:"badge_id"`
	PunchedAt time.Time `json:"punched_at"`
	Method    string    `json:"method"`
}

func (s *Server) handlePunch(w http.ResponseWriter, r *http.Request) {
	token, found := strings.CutPrefix(r.Header.Get("Authorization"), "Bearer ")
	device, ok := s.Auth.DeviceFor(token)
	if !found || !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{"error": "invalid device token"})
		return
	}

	var req punchRequest
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, maxBodyBytes))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": "body must be valid JSON with badge_id, punched_at and method"})
		return
	}
	now := s.Now()
	if msg := validate(req, now); msg != "" {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": msg})
		return
	}

	punch := Punch{
		ID:         punchID(device.Tenant, device.ID, req.BadgeID, req.PunchedAt),
		Tenant:     device.Tenant,
		DeviceID:   device.ID,
		BadgeID:    req.BadgeID,
		PunchedAt:  req.PunchedAt.UTC(),
		Method:     req.Method,
		ReceivedAt: now.UTC(),
	}
	if err := s.Publisher.Publish(r.Context(), punch); err != nil {
		// 503 tells the device to keep the punch buffered and retry.
		writeJSON(w, http.StatusServiceUnavailable, map[string]string{"error": "temporarily unable to accept punches"})
		return
	}
	writeJSON(w, http.StatusAccepted, map[string]string{"id": punch.ID})
}

func validate(req punchRequest, now time.Time) string {
	switch {
	case strings.TrimSpace(req.BadgeID) == "":
		return "badge_id is required"
	case !validMethods[req.Method]:
		return "method must be biometric, rfid or qr"
	case req.PunchedAt.IsZero():
		return "punched_at is required"
	case req.PunchedAt.After(now.Add(maxClockSkew)):
		return "punched_at is in the future"
	case req.PunchedAt.Before(now.Add(-maxPunchAge)):
		return "punched_at is too old"
	}
	return ""
}

// punchID is deterministic so the same punch sent twice (a device retry) gets one id,
// and the consumer can drop duplicates.
func punchID(tenant, deviceID, badgeID string, at time.Time) string {
	sum := sha256.Sum256([]byte(fmt.Sprintf("%s|%s|%s|%d", tenant, deviceID, badgeID, at.UnixMilli())))
	return hex.EncodeToString(sum[:16])
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}
