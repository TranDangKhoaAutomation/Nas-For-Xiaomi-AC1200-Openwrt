package nasnet

import (
	"context"
	"errors"
	"net"
	"reflect"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestBackupStopLogsOffWithFreshContextBeforeClosingSocket(t *testing.T) {
	conn, peer := net.Pipe()
	defer peer.Close()
	old, cancel := context.WithCancel(context.Background())
	var order []string
	b := &backupSession{conn: conn, cancel: func() { cancel(); order = append(order, "cancel") },
		unmount: func(cleanup context.Context) error {
			if old.Err() == nil || cleanup.Err() != nil {
				t.Fatal("cleanup inherited read cancellation")
			}
			if _, ok := cleanup.Deadline(); !ok {
				t.Fatal("unbounded cleanup")
			}
			order = append(order, "unmount")
			return errors.New("tree already gone")
		},
		logoff: func(cleanup context.Context) error {
			if err := conn.SetDeadline(time.Now().Add(time.Second)); err != nil {
				t.Fatal("socket closed before LOGOFF")
			}
			order = append(order, "logoff")
			return nil
		}}
	b.stop()
	b.stop()
	if !reflect.DeepEqual(order, []string{"cancel", "unmount", "logoff"}) {
		t.Fatal(order)
	}
	if err := conn.SetDeadline(time.Now()); err == nil {
		t.Fatal("socket was not closed")
	}
}

func TestBackupExpiryReleasesSessionAndRegistry(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	var released atomic.Int32
	b := &backupSession{cancel: cancel, logoff: func(context.Context) error { released.Add(1); return nil }}
	const id = "cleanup-expiry-test"
	trackBackupSession(ctx, id, b)
	cancel() // The same Done path is used by the eight-minute deadline.
	deadline := time.Now().Add(time.Second)
	for BackupProgress(id) != "{}" || released.Load() != 1 {
		if time.Now().After(deadline) {
			t.Fatal("expired session retained in registry or LOGOFF not attempted")
		}
		time.Sleep(time.Millisecond)
	}
	BackupStop(id)
	if released.Load() != 1 {
		t.Fatal("expired session logged off twice")
	}
}

func TestConcurrentBackupStopClosesSessionOnce(t *testing.T) {
	var released atomic.Int32
	b := &backupSession{logoff: func(context.Context) error { released.Add(1); return nil }}
	var calls sync.WaitGroup
	for range 20 {
		calls.Go(b.stop)
	}
	calls.Wait()
	if released.Load() != 1 {
		t.Fatal("concurrent stops sent duplicate LOGOFF")
	}
}
