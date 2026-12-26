package main

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

var fixedNow = time.Date(2026, 12, 26, 9, 0, 0, 0, time.UTC)

type recordingPublisher struct {
	got []Punch
	err error
}

func (r *recordingPublisher) Publish(_ context.Context, p Punch) error {
	if r.err != nil {
		return r.err
	}
	r.got = append(r.got, p)
	return nil
}

func newServer(pub *recordingPublisher) http.Handler {
	auth := TokenTable{"acme/gate-1": "gate-1-secret-token", "acme/gate-2": "gate-2-secret-token", "globex/gate-1": "globex-1-secret-token"}
	return (&Server{Auth: auth, Publisher: pub, Now: func() time.Time { return fixedNow }}).Handler()
}

func post(h http.Handler, auth, body string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(http.MethodPost, "/v1/punches", strings.NewReader(body))
	if auth != "" {
		req.Header.Set("Authorization", auth)
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

const goodBody = `{"badge_id":"B-1001","punched_at":"2026-12-26T08:58:00Z","method":"rfid"}`

func TestAcceptsAValidPunch(t *testing.T) {
	pub := &recordingPublisher{}
	rec := post(newServer(pub), "Bearer gate-1-secret-token", goodBody)

	if rec.Code != http.StatusAccepted {
		t.Fatalf("status = %d, body %s", rec.Code, rec.Body)
	}
	if len(pub.got) != 1 {
		t.Fatalf("published %d punches, want 1", len(pub.got))
	}
	p := pub.got[0]
	if p.Tenant != "acme" || p.DeviceID != "gate-1" || p.BadgeID != "B-1001" || p.Method != "rfid" {
		t.Errorf("unexpected punch %+v", p)
	}
	if !p.ReceivedAt.Equal(fixedNow) {
		t.Errorf("received_at = %v, want %v", p.ReceivedAt, fixedNow)
	}
}

func TestDeviceComesFromTheTokenNotTheBody(t *testing.T) {
	pub := &recordingPublisher{}
	body := `{"device_id":"gate-2","badge_id":"B-1","punched_at":"2026-12-26T08:58:00Z","method":"rfid"}`
	if rec := post(newServer(pub), "Bearer gate-1-secret-token", body); rec.Code != http.StatusBadRequest {
		t.Fatalf("a device claiming to be another must be refused, got %d", rec.Code)
	}
}

func TestResendingTheSamePunchGivesTheSameID(t *testing.T) {
	pub := &recordingPublisher{}
	h := newServer(pub)
	post(h, "Bearer gate-1-secret-token", goodBody)
	post(h, "Bearer gate-1-secret-token", goodBody)
	post(h, "Bearer gate-2-secret-token", goodBody)
	if pub.got[0].ID != pub.got[1].ID {
		t.Error("a retried punch must keep its id so duplicates can be dropped")
	}
	if pub.got[0].ID == pub.got[2].ID {
		t.Error("the same badge on another device is a different punch")
	}
}

func TestTheCompanyComesFromTheTokenToo(t *testing.T) {
	pub := &recordingPublisher{}
	h := newServer(pub)
	post(h, "Bearer gate-1-secret-token", goodBody)
	post(h, "Bearer globex-1-secret-token", goodBody) // same device name, same badge, same time, other company
	if pub.got[0].Tenant != "acme" || pub.got[1].Tenant != "globex" {
		t.Fatalf("tenants = %q, %q", pub.got[0].Tenant, pub.got[1].Tenant)
	}
	if pub.got[0].ID == pub.got[1].ID {
		t.Error("two companies' punches must never share an id")
	}
}

func TestRejections(t *testing.T) {
	cases := []struct {
		name   string
		auth   string
		body   string
		status int
	}{
		{"no token", "", goodBody, 401},
		{"wrong token", "Bearer nope-nope-nope-nope", goodBody, 401},
		{"token without Bearer", "gate-1-secret-token", goodBody, 401},
		{"not json", "Bearer gate-1-secret-token", "hello", 400},
		{"unknown field", "Bearer gate-1-secret-token", `{"badge_id":"B","punched_at":"2026-12-26T08:58:00Z","method":"rfid","x":1}`, 400},
		{"missing badge", "Bearer gate-1-secret-token", `{"punched_at":"2026-12-26T08:58:00Z","method":"rfid"}`, 400},
		{"unknown method", "Bearer gate-1-secret-token", `{"badge_id":"B","punched_at":"2026-12-26T08:58:00Z","method":"telepathy"}`, 400},
		{"missing time", "Bearer gate-1-secret-token", `{"badge_id":"B","method":"rfid"}`, 400},
		{"in the future", "Bearer gate-1-secret-token", `{"badge_id":"B","punched_at":"2026-12-26T09:30:00Z","method":"rfid"}`, 400},
		{"too old", "Bearer gate-1-secret-token", `{"badge_id":"B","punched_at":"2026-01-01T00:00:00Z","method":"rfid"}`, 400},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			pub := &recordingPublisher{}
			rec := post(newServer(pub), c.auth, c.body)
			if rec.Code != c.status {
				t.Errorf("status = %d, want %d (%s)", rec.Code, c.status, rec.Body)
			}
			if len(pub.got) != 0 {
				t.Error("a rejected punch must not be published")
			}
		})
	}
}

func TestBufferedPunchFromYesterdayIsAccepted(t *testing.T) {
	body := `{"badge_id":"B","punched_at":"2026-12-25T22:00:00Z","method":"biometric"}`
	if rec := post(newServer(&recordingPublisher{}), "Bearer gate-1-secret-token", body); rec.Code != http.StatusAccepted {
		t.Fatalf("status = %d", rec.Code)
	}
}

func TestPublisherFailureAsksTheDeviceToRetry(t *testing.T) {
	pub := &recordingPublisher{err: errors.New("redis down")}
	rec := post(newServer(pub), "Bearer gate-1-secret-token", goodBody)
	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, want 503", rec.Code)
	}
	if strings.Contains(rec.Body.String(), "redis") {
		t.Error("internal error details must not reach the device")
	}
}

func TestHealth(t *testing.T) {
	rec := httptest.NewRecorder()
	newServer(&recordingPublisher{}).ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d", rec.Code)
	}
}

func TestParseTokenTable(t *testing.T) {
	if _, err := ParseTokenTable("gate-1:short"); err == nil {
		t.Error("a short token must be refused")
	}
	if _, err := ParseTokenTable(""); err == nil {
		t.Error("an empty configuration must be refused")
	}
	for _, bad := range []string{"gate-1:0123456789abcdef", "/gate-1:0123456789abcdef", "acme/:0123456789abcdef"} {
		if _, err := ParseTokenTable(bad); err == nil {
			t.Errorf("%q must be refused: every device belongs to a company (company/device:token)", bad)
		}
	}
	table, err := ParseTokenTable("acme/gate-1:0123456789abcdef, acme/gate-2:fedcba9876543210")
	if err != nil || len(table) != 2 {
		t.Fatalf("table = %v, err = %v", table, err)
	}
	if d, ok := table.DeviceFor("fedcba9876543210"); !ok || d.Tenant != "acme" || d.ID != "gate-2" {
		t.Errorf("device = %+v, ok = %v", d, ok)
	}
}
