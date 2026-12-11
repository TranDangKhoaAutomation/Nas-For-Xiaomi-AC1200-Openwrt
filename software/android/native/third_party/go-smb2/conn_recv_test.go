package smb2

import (
	"context"
	"errors"
	"io"
	"os"
	"sync"
	"testing"
	"time"
)

func recvFixture(ctx context.Context) (*conn, *requestResponse) {
	c := &conn{outstandingRequests: newOutstandingRequests()}
	rr := &requestResponse{
		msgId: 1,
		ctx:   ctx,
		recv:  make(chan []byte, 1),
	}
	c.outstandingRequests.set(rr.msgId, rr)
	return c, rr
}

func TestConnRecvClosedChannelWithoutErrorReturnsTransportError(t *testing.T) {
	c, rr := recvFixture(context.Background())
	close(rr.recv)

	pkt, err := c.recv(rr)
	if pkt != nil {
		t.Fatalf("recv packet = %x, want nil", pkt)
	}
	var transportErr *TransportError
	if !errors.As(err, &transportErr) || !errors.Is(transportErr.Err, io.EOF) {
		t.Fatalf("recv error = %v, want TransportError wrapping EOF", err)
	}
}

func TestConnRecvReturnsShutdownErrorFromClosedChannel(t *testing.T) {
	c, rr := recvFixture(context.Background())
	want := errors.New("synthetic transport shutdown")
	rr.err = want
	close(rr.recv)

	_, err := c.recv(rr)
	if !errors.Is(err, want) {
		t.Fatalf("recv error = %v, want %v", err, want)
	}
}

func TestConnRecvRejectsEmptyAndTruncatedPackets(t *testing.T) {
	for _, packet := range [][]byte{nil, {}, make([]byte, 63)} {
		c, rr := recvFixture(context.Background())
		rr.recv <- packet

		got, err := c.recv(rr)
		if got != nil {
			t.Errorf("recv packet length %d = %x, want nil", len(packet), got)
		}
		var invalid *InvalidResponseError
		if !errors.As(err, &invalid) {
			t.Errorf("recv packet length %d error = %v, want InvalidResponseError", len(packet), err)
		}
	}
}

func TestConnRecvCancelledContextDoesNotParsePacket(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	c, rr := recvFixture(ctx)
	cancel()

	pkt, err := c.recv(rr)
	if pkt != nil {
		t.Fatalf("recv packet = %x, want nil", pkt)
	}
	var contextErr *ContextError
	if !errors.As(err, &contextErr) {
		t.Fatalf("recv error = %v, want ContextError", err)
	}
}

func TestConnRecvDeadlineReturnsContextError(t *testing.T) {
	ctx, cancel := context.WithDeadline(context.Background(), time.Now().Add(-time.Second))
	defer cancel()
	c, rr := recvFixture(ctx)

	pkt, err := c.recv(rr)
	if pkt != nil {
		t.Fatalf("recv packet = %x, want nil", pkt)
	}
	var contextErr *ContextError
	if !errors.As(err, &contextErr) || !contextErr.Timeout() {
		t.Fatalf("recv error = %v, want timed-out ContextError", err)
	}
}

func TestConnRecvConcurrentCancellationAndShutdownAlwaysReturnsError(t *testing.T) {
	for i := 0; i < 200; i++ {
		ctx, cancel := context.WithCancel(context.Background())
		c, rr := recvFixture(ctx)
		var wg sync.WaitGroup
		wg.Add(2)
		go func() {
			defer wg.Done()
			cancel()
		}()
		go func() {
			defer wg.Done()
			c.outstandingRequests.shutdown(os.ErrClosed)
		}()

		pkt, err := c.recv(rr)
		wg.Wait()
		if pkt != nil || err == nil {
			t.Fatalf("iteration %d: recv = (%x, %v), want nil packet and error", i, pkt, err)
		}
	}
}

func TestTreeConnRecvClosedChannelDoesNotPanic(t *testing.T) {
	c, rr := recvFixture(context.Background())
	close(rr.recv)
	s := &session{conn: c, sessionId: 7}
	tc := &treeConn{session: s, treeId: 9}

	pkt, err := tc.recv(rr)
	if pkt != nil || err == nil {
		t.Fatalf("tree recv = (%x, %v), want nil packet and error", pkt, err)
	}
}
