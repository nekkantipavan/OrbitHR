package main

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"strconv"
	"strings"
	"sync"
	"time"
)

// RedisPublisher appends each punch to a Redis stream, where the Django workers read it. It speaks the small
// part of the Redis protocol it needs (AUTH and XADD), so the gateway has no dependencies.
//
// The stream is the buffer between devices and the database: if Django is down, punches wait in Redis. If Redis
// itself is down, Publish fails and the gateway answers 503, which tells the device to keep the punch and retry.
type RedisPublisher struct {
	Addr     string
	Password string
	Stream   string
	MaxLen   int           // approximate cap on the stream length; 0 means one million
	Timeout  time.Duration // per connect and per command; 0 means 2 seconds

	mu   sync.Mutex
	conn net.Conn
	r    *bufio.Reader
}

func (p *RedisPublisher) timeout() time.Duration {
	if p.Timeout > 0 {
		return p.Timeout
	}
	return 2 * time.Second
}

func (p *RedisPublisher) Publish(ctx context.Context, punch Punch) error {
	maxLen := p.MaxLen
	if maxLen == 0 {
		maxLen = 1_000_000
	}
	cmd := []string{
		"XADD", p.Stream, "MAXLEN", "~", strconv.Itoa(maxLen), "*",
		"id", punch.ID, "tenant", punch.Tenant, "device", punch.DeviceID, "badge", punch.BadgeID,
		"method", punch.Method,
		"punched_at", punch.PunchedAt.UTC().Format(time.RFC3339),
		"received_at", punch.ReceivedAt.UTC().Format(time.RFC3339),
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	// One retry on a fresh connection: a Redis restart leaves us holding a dead one. A retry can add the punch
	// twice; the consumer drops the copy because both carry the same punch id.
	var err error
	for attempt := 0; attempt < 2; attempt++ {
		if err = ctx.Err(); err != nil {
			return err
		}
		if err = p.do(ctx, cmd); err == nil {
			return nil
		}
		var serverErr redisError
		if errors.As(err, &serverErr) {
			return err // Redis answered and refused: retrying will not help
		}
		p.drop()
	}
	return err
}

type redisError string

func (e redisError) Error() string { return "redis: " + string(e) }

func (p *RedisPublisher) drop() {
	if p.conn != nil {
		p.conn.Close()
	}
	p.conn, p.r = nil, nil
}

func (p *RedisPublisher) connect(ctx context.Context) error {
	if p.conn != nil {
		return nil
	}
	dialer := net.Dialer{Timeout: p.timeout()}
	conn, err := dialer.DialContext(ctx, "tcp", p.Addr)
	if err != nil {
		return err
	}
	p.conn, p.r = conn, bufio.NewReader(conn)
	if p.Password != "" {
		if err := p.roundTrip([]string{"AUTH", p.Password}); err != nil {
			p.drop()
			return err
		}
	}
	return nil
}

func (p *RedisPublisher) do(ctx context.Context, cmd []string) error {
	if err := p.connect(ctx); err != nil {
		return err
	}
	return p.roundTrip(cmd)
}

func (p *RedisPublisher) roundTrip(cmd []string) error {
	_ = p.conn.SetDeadline(time.Now().Add(p.timeout()))
	var b strings.Builder
	fmt.Fprintf(&b, "*%d\r\n", len(cmd))
	for _, arg := range cmd {
		fmt.Fprintf(&b, "$%d\r\n%s\r\n", len(arg), arg)
	}
	if _, err := io.WriteString(p.conn, b.String()); err != nil {
		return err
	}
	line, err := p.r.ReadString('\n')
	if err != nil {
		return err
	}
	line = strings.TrimRight(line, "\r\n")
	switch {
	case strings.HasPrefix(line, "-"):
		return redisError(strings.TrimPrefix(line, "-"))
	case strings.HasPrefix(line, "$"): // a bulk string, such as the new stream entry's id
		size, err := strconv.Atoi(line[1:])
		if err != nil {
			return fmt.Errorf("redis: bad reply %q", line)
		}
		if size >= 0 {
			if _, err := io.CopyN(io.Discard, p.r, int64(size)+2); err != nil {
				return err
			}
		}
	}
	return nil
}
