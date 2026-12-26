package main

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

// logPublisher writes each punch as a JSON line. It is only for local work without Redis: punches are not kept.
type logPublisher struct{ log *slog.Logger }

func (p logPublisher) Publish(_ context.Context, punch Punch) error {
	line, err := json.Marshal(punch)
	if err != nil {
		return err
	}
	p.log.Info("punch", slog.String("event", string(line)))
	return nil
}

func main() {
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))

	tokens, err := ParseTokenTable(os.Getenv("GATEWAY_DEVICE_TOKENS"))
	if err != nil {
		log.Error("configuration", slog.String("error", err.Error()))
		os.Exit(1)
	}
	addr := os.Getenv("GATEWAY_ADDR")
	if addr == "" {
		addr = ":8081"
	}

	var publisher Publisher = logPublisher{log}
	if redisAddr := os.Getenv("REDIS_ADDR"); redisAddr != "" {
		stream := os.Getenv("GATEWAY_STREAM")
		if stream == "" {
			stream = "punches"
		}
		publisher = &RedisPublisher{Addr: redisAddr, Password: os.Getenv("REDIS_PASSWORD"), Stream: stream}
		log.Info("publishing punches to redis", slog.String("addr", redisAddr), slog.String("stream", stream))
	} else {
		log.Warn("REDIS_ADDR is not set: punches are only logged and will be lost")
	}

	server := &http.Server{
		Addr:              addr,
		Handler:           (&Server{Auth: tokens, Publisher: publisher, Now: time.Now}).Handler(),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      10 * time.Second,
	}

	stop, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	go func() {
		<-stop.Done()
		shutdown, done := context.WithTimeout(context.Background(), 10*time.Second)
		defer done()
		_ = server.Shutdown(shutdown)
	}()

	log.Info("gateway listening", slog.String("addr", addr))
	if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Error("server", slog.String("error", err.Error()))
		os.Exit(1)
	}
}
