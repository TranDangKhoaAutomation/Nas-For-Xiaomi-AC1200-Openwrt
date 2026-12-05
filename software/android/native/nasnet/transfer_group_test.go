package nasnet

import (
	"context"
	"sync"
	"testing"
)

func TestTransferGroupCancellationAndLifetime(t *testing.T) {
	a, doneA := beginTransfer()
	b, doneB := beginTransfer()
	transferTotal.Add(40)
	transferred.Add(10)
	doneA()
	doneA() // completion must be idempotent
	if !transferActive.Load() || b.Err() != nil || transferTotal.Load() != 40 {
		t.Fatal("one file reset the active batch")
	}
	CancelTransfer()
	if a.Err() != context.Canceled || b.Err() != context.Canceled {
		t.Fatal("cancel did not reach every file")
	}
	c, doneC := beginTransfer()
	if c.Err() != context.Canceled {
		t.Fatal("queued file escaped canceled batch")
	}
	doneB()
	doneC()
	fresh, finish := beginTransfer()
	if fresh.Err() != nil || transferred.Load() != 0 || transferTotal.Load() != 0 {
		t.Fatal("new group inherited canceled state")
	}
	finish()
	if transferActive.Load() {
		t.Fatal("group remained active")
	}
}

func TestConcurrentTransferFinish(t *testing.T) {
	var wg sync.WaitGroup
	_, anchor := beginTransfer()
	for i := 0; i < 64; i++ {
		_, finish := beginTransfer()
		wg.Add(1)
		go func() { defer wg.Done(); transferred.Add(1); finish() }()
	}
	wg.Wait()
	if transferred.Load() != 64 || !transferActive.Load() {
		t.Fatal("lost concurrent progress")
	}
	anchor()
}
