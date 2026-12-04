package nasnet

import (
	"context"
	"encoding/json"
	"net"
	"os"
	"strconv"
	"testing"
	"time"
)

// Opt-in real SMB protocol check. The fixture is a disposable authenticated
// loopback server; production host validation and router credentials are unused.
func TestLoopbackBackupStopLogoffAcknowledged(t *testing.T) {
	location := os.Getenv("MYNAS_SMB_LOOPBACK_FIXTURE")
	if location == "" {
		t.Skip("No disposable loopback SMB fixture configured")
	}
	raw, err := os.ReadFile(location)
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		User, Password, Share string
		Port                  int
	}
	if err := json.Unmarshal(raw, &fixture); err != nil {
		t.Fatal(err)
	}
	for cycle := range 20 {
		ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
		conn, err := net.DialTimeout("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(fixture.Port)), 3*time.Second)
		if err != nil {
			cancel()
			t.Fatal(err)
		}
		id, err := openBackupSession(ctx, cancel, conn, "loopback-test", fixture.User, fixture.Password, fixture.Share)
		if err != nil {
			t.Fatal("open backup session:", err)
		}
		backupMu.Lock()
		b := backups[id]
		backupMu.Unlock()
		if err := BackupPing(id); err != nil {
			BackupStop(id)
			t.Fatal("share ping:", err)
		}
		unmount, logoff := b.unmount, b.logoff
		var unmountErr, logoffErr error
		var unmountAck, logoffAck bool
		b.unmount = func(c context.Context) error {
			unmountErr = unmount(c)
			unmountAck = unmountErr == nil
			return unmountErr
		}
		b.logoff = func(c context.Context) error { logoffErr = logoff(c); logoffAck = logoffErr == nil; return logoffErr }
		if cycle%2 == 0 {
			BackupStop(id)
		} else {
			cancel() // Exercise the deadline/cancellation watcher on a real SMB session.
			deadline := time.Now().Add(time.Second)
			for BackupProgress(id) != "{}" {
				if time.Now().After(deadline) {
					t.Fatal("expiry watcher retained session")
				}
				time.Sleep(time.Millisecond)
			}
			b.stop() // Wait for the watcher's idempotent cleanup to finish.
		}
		BackupStop(id)
		if !unmountAck || !logoffAck {
			t.Fatalf("cycle %d: TREE_DISCONNECT=%v LOGOFF=%v", cycle+1, unmountErr, logoffErr)
		}
		if BackupProgress(id) != "{}" {
			t.Fatal("stopped backup still registered")
		}
		if err := conn.SetDeadline(time.Now()); err == nil {
			t.Fatal("stopped socket remains open")
		}
	}
	backupMu.Lock()
	count := len(backups)
	backupMu.Unlock()
	if count != 0 {
		t.Fatalf("%d backup sessions retained after repeated stop", count)
	}
}
