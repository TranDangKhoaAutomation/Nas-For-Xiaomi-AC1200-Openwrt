package nasnet

import (
	"context"
	"net"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/hirochachacha/go-smb2"
)

func TestWrappedSMBTimeoutIsLocalizedAndNotAnAuthenticationFailure(t *testing.T) {
	err := &smb2.TransportError{Err: &net.OpError{Op: "read", Net: "tcp", Err: os.ErrDeadlineExceeded}}
	message := connectionError(context.Background(), err).Error()
	if !strings.HasPrefix(message, "NAS không phản hồi") || strings.Contains(message, "read tcp") {
		t.Fatal("transport timeout leaked or was misclassified", message)
	}
	if message := connectionError(context.Background(), &smb2.TransportError{Err: os.ErrClosed}).Error(); !strings.HasPrefix(message, "Mất kết nối NAS") {
		t.Fatal("closed transport was not recognized", message)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if message := connectionError(ctx, err).Error(); message != "Đã hủy kết nối NAS" {
		t.Fatal(message)
	}
}

func TestRecursiveDeleteRejectsShareRootAndTraversal(t *testing.T) {
	for _, path := range []string{"", ".", "/", "..", "folder/../other"} {
		if err := RemoveTree(path); err == nil || err.Error() == "Chưa kết nối NAS" {
			t.Fatal("unsafe target was not rejected before session access", path, err)
		}
	}
}

func TestConnectionCancelInterruptsMutexWait(t *testing.T) {
	filesMu.Lock()
	op := beginConnectionOperation(time.Second)
	done := make(chan error, 1)
	go func() {
		err := lockConnection(op.ctx)
		if err == nil {
			filesMu.Unlock()
		}
		done <- err
	}()
	CancelConnection()
	select {
	case err := <-done:
		if err != context.Canceled {
			t.Fatal(err)
		}
	case <-time.After(300 * time.Millisecond):
		t.Fatal("cancel waits on files mutex")
	}
	filesMu.Unlock()
	op.finish()
}

func TestConnectionCancelClosesPendingSocket(t *testing.T) {
	a, b := net.Pipe()
	defer a.Close()
	defer b.Close()
	op := beginConnectionOperation(time.Second)
	defer op.finish()
	if err := op.bind(a); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { _, err := a.Read(make([]byte, 1)); done <- err }()
	CancelConnection()
	select {
	case err := <-done:
		if err == nil {
			t.Fatal("read did not fail")
		}
	case <-time.After(300 * time.Millisecond):
		t.Fatal("pending socket not canceled")
	}
}

func TestConnectionSuccessfulSocketSurvivesOperationAndOldFinish(t *testing.T) {
	old := beginConnectionOperation(time.Second)
	current := beginConnectionOperation(time.Second)
	old.finish()
	a, b := net.Pipe()
	defer a.Close()
	defer b.Close()
	if err := current.bind(a); err != nil {
		t.Fatal(err)
	}
	if err := current.preserve(); err != nil {
		t.Fatal(err)
	}
	current.finish()
	done := make(chan error, 1)
	go func() { _, err := b.Write([]byte{7}); done <- err }()
	a.SetReadDeadline(time.Now().Add(time.Second))
	data := make([]byte, 1)
	if _, err := a.Read(data); err != nil || data[0] != 7 {
		t.Fatal("successful connection was closed", err)
	}
	if err := <-done; err != nil {
		t.Fatal(err)
	}
}
