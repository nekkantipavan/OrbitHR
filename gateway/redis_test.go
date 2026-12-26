package main

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"net"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

// fakeRedis speaks just enough of the Redis protocol (RESP) to record commands and answer them.
type fakeRedis struct {
	ln       net.Listener
	mu       sync.Mutex
	commands [][]string
	reply    func(cmd []string) string // raw reply; default is +OK / a stream id
	dropNext bool                      // close the connection after reading the next command, without replying
	accepted int
}

func newFakeRedis(t *testing.T) *fakeRedis {
	t.Helper()
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	f := &fakeRedis{ln: ln}
	t.Cleanup(func() { ln.Close() })
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			f.mu.Lock()
			f.accepted++
			f.mu.Unlock()
			go f.serve(conn)
		}
	}()
	return f
}

func readCommand(r *bufio.Reader) ([]string, error) {
	line, err := r.ReadString('\n')
	if err != nil {
		return nil, err
	}
	n, _ := strconv.Atoi(strings.TrimSpace(line[1:]))
	cmd := make([]string, 0, n)
	for i := 0; i < n; i++ {
		head, err := r.ReadString('\n')
		if err != nil {
			return nil, err
		}
		size, _ := strconv.Atoi(strings.TrimSpace(head[1:]))
		buf := make([]byte, size+2)
		if _, err := io.ReadFull(r, buf); err != nil {
			return nil, err
		}
		cmd = append(cmd, string(buf[:size]))
	}
	return cmd, nil
}

func (f *fakeRedis) serve(conn net.Conn) {
	defer conn.Close()
	r := bufio.NewReader(conn)
	for {
		cmd, err := readCommand(r)
		if err != nil {
			return
		}
		f.mu.Lock()
		f.commands = append(f.commands, cmd)
		drop := f.dropNext
		f.dropNext = false
		reply := f.reply
		f.mu.Unlock()
		if drop {
			return
		}
		out := "+OK\r\n"
		if strings.EqualFold(cmd[0], "XADD") {
			out = "$15\r\n1700000000000-0\r\n"
		}
		if reply != nil {
			out = reply(cmd)
		}
		conn.Write([]byte(out))
	}
}

func (f *fakeRedis) sent() [][]string {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([][]string(nil), f.commands...)
}

var samplePunch = Punch{
	ID: "abc123", Tenant: "acme", DeviceID: "gate-1", BadgeID: "B-1001", Method: "rfid",
	PunchedAt:  time.Date(2026, 12, 26, 8, 58, 0, 0, time.UTC),
	ReceivedAt: time.Date(2026, 12, 26, 9, 0, 0, 0, time.UTC),
}

func fieldsOf(cmd []string) map[string]string {
	m := map[string]string{}
	for i := 0; i+1 < len(cmd); i += 2 {
		m[cmd[i]] = cmd[i+1]
	}
	return m
}

func TestRedisPublisherAddsOnePunchToTheStream(t *testing.T) {
	f := newFakeRedis(t)
	pub := &RedisPublisher{Addr: f.ln.Addr().String(), Stream: "punches"}
	if err := pub.Publish(context.Background(), samplePunch); err != nil {
		t.Fatal(err)
	}
	cmds := f.sent()
	if len(cmds) != 1 || !strings.EqualFold(cmds[0][0], "XADD") || cmds[0][1] != "punches" {
		t.Fatalf("commands = %v", cmds)
	}
	// XADD punches MAXLEN ~ 1000000 * field value ...
	args := cmds[0][2:]
	if args[0] != "MAXLEN" || args[1] != "~" || args[3] != "*" {
		t.Fatalf("args = %v", args)
	}
	got := fieldsOf(args[4:])
	want := map[string]string{
		"id": "abc123", "tenant": "acme", "device": "gate-1", "badge": "B-1001", "method": "rfid",
		"punched_at": "2026-12-26T08:58:00Z", "received_at": "2026-12-26T09:00:00Z",
	}
	for k, v := range want {
		if got[k] != v {
			t.Errorf("%s = %q, want %q", k, got[k], v)
		}
	}
}

func TestRedisPublisherSignsInWhenAPasswordIsSet(t *testing.T) {
	f := newFakeRedis(t)
	pub := &RedisPublisher{Addr: f.ln.Addr().String(), Stream: "punches", Password: "s3cret"}
	if err := pub.Publish(context.Background(), samplePunch); err != nil {
		t.Fatal(err)
	}
	cmds := f.sent()
	if len(cmds) != 2 || !strings.EqualFold(cmds[0][0], "AUTH") || cmds[0][1] != "s3cret" {
		t.Fatalf("commands = %v", cmds)
	}
}

func TestRedisPublisherReusesItsConnection(t *testing.T) {
	f := newFakeRedis(t)
	pub := &RedisPublisher{Addr: f.ln.Addr().String(), Stream: "punches"}
	for i := 0; i < 3; i++ {
		if err := pub.Publish(context.Background(), samplePunch); err != nil {
			t.Fatal(err)
		}
	}
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.accepted != 1 {
		t.Errorf("opened %d connections for 3 punches, want 1", f.accepted)
	}
}

func TestRedisPublisherReconnectsAfterTheServerDropsTheConnection(t *testing.T) {
	f := newFakeRedis(t)
	pub := &RedisPublisher{Addr: f.ln.Addr().String(), Stream: "punches"}
	if err := pub.Publish(context.Background(), samplePunch); err != nil {
		t.Fatal(err)
	}
	f.mu.Lock()
	f.dropNext = true
	f.mu.Unlock()
	if err := pub.Publish(context.Background(), samplePunch); err != nil {
		t.Fatalf("one dropped connection should be retried, got %v", err)
	}
}

func TestRedisPublisherReportsAServerError(t *testing.T) {
	f := newFakeRedis(t)
	f.reply = func([]string) string { return "-ERR out of memory\r\n" }
	pub := &RedisPublisher{Addr: f.ln.Addr().String(), Stream: "punches"}
	err := pub.Publish(context.Background(), samplePunch)
	if err == nil || !strings.Contains(err.Error(), "out of memory") {
		t.Fatalf("err = %v", err)
	}
}

func TestRedisPublisherFailsFastWhenRedisIsDown(t *testing.T) {
	ln, _ := net.Listen("tcp", "127.0.0.1:0")
	addr := ln.Addr().String()
	ln.Close() // nothing listens here now
	pub := &RedisPublisher{Addr: addr, Stream: "punches", Timeout: 300 * time.Millisecond}
	start := time.Now()
	if err := pub.Publish(context.Background(), samplePunch); err == nil {
		t.Fatal("expected an error")
	}
	if time.Since(start) > 3*time.Second {
		t.Error("a down Redis must not hold the device's request for long")
	}
}

func TestRedisPublisherSurvivesConcurrentUse(t *testing.T) {
	f := newFakeRedis(t)
	pub := &RedisPublisher{Addr: f.ln.Addr().String(), Stream: "punches"}
	var wg sync.WaitGroup
	for i := 0; i < 20; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			p := samplePunch
			p.ID = fmt.Sprint(i)
			if err := pub.Publish(context.Background(), p); err != nil {
				t.Error(err)
			}
		}(i)
	}
	wg.Wait()
	if n := len(f.sent()); n != 20 {
		t.Errorf("redis got %d punches, want 20", n)
	}
}
