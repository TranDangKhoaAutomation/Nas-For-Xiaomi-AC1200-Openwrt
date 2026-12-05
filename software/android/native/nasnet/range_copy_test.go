package nasnet

import (
	"bytes"
	"context"
	"errors"
	"io"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type parallelProbe struct {
	data         []byte
	mu           sync.Mutex
	active, peak int
	ready        chan struct{}
	arrived      atomic.Int32
	fail         bool
}

func (p *parallelProbe) ReadAt(out []byte, offset int64) (int, error) {
	return bytes.NewReader(p.data).ReadAt(out, offset)
}
func (p *parallelProbe) WriteAt(in []byte, offset int64) (int, error) {
	p.mu.Lock()
	p.active++
	if p.active > p.peak {
		p.peak = p.active
	}
	p.mu.Unlock()
	defer func() { p.mu.Lock(); p.active--; p.mu.Unlock() }()
	if p.ready != nil {
		if p.arrived.Add(1) == 4 {
			close(p.ready)
		}
		select {
		case <-p.ready:
		case <-time.After(3 * time.Second):
			return 0, errors.New("ranges did not overlap")
		}
	}
	if p.fail && offset == rangeChunkSize {
		return 0, io.ErrClosedPipe
	}
	time.Sleep(time.Millisecond)
	p.mu.Lock()
	n := copy(p.data[int(offset):], in)
	p.mu.Unlock()
	return n, nil
}
func patternedData(n int) []byte {
	data := make([]byte, n)
	for i := range data {
		data[i] = byte((i*31+(i>>10))%251 + 1)
	}
	return data
}
func TestSingleFileHasFourConcurrentRangesAndExactOffsets(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source := patternedData(8*rangeChunkSize + 193)
	out := &parallelProbe{data: make([]byte, len(source)), ready: make(chan struct{})}
	var done atomic.Int64
	if err := copyFileRanges(context.Background(), out, bytes.NewReader(source), 0, int64(len(source)), 4, func(n int64) { done.Add(n) }, nil); err != nil {
		t.Fatal(err)
	}
	if out.peak != 4 || done.Load() != int64(len(source)) || !bytes.Equal(out.data, source) {
		t.Fatal("single-file ranges were serialized, overlapped or lost bytes", out.peak, done.Load())
	}
}
func TestRangeBudgetIsSharedAcrossFilesAndCancellationDoesNotLeak(t *testing.T) {
	SetTransferParallelism(2)
	defer SetTransferParallelism(2)
	dataLanes.mu.Lock()
	dataLanes.peak = 0
	dataLanes.mu.Unlock()
	var wg sync.WaitGroup
	errs := make(chan error, 4)
	for i := 0; i < 4; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			src := patternedData(4 * rangeChunkSize)
			dst := &parallelProbe{data: make([]byte, len(src))}
			errs <- copyFileRanges(context.Background(), dst, bytes.NewReader(src), 0, int64(len(src)), 4, nil, nil)
		}()
	}
	wg.Wait()
	close(errs)
	for err := range errs {
		if err != nil {
			t.Fatal(err)
		}
	}
	dataLanes.mu.Lock()
	peak, active := dataLanes.peak, dataLanes.active
	dataLanes.mu.Unlock()
	if peak != 2 || active != 0 {
		t.Fatal("global budget exceeded or leaked", peak, active)
	}
	ctx, cancel := context.WithCancel(context.Background())
	if err := dataLanes.acquire(ctx); err != nil {
		t.Fatal(err)
	}
	if err := dataLanes.acquire(ctx); err != nil {
		t.Fatal(err)
	}
	wait := make(chan error, 1)
	go func() { wait <- dataLanes.acquire(ctx) }()
	cancel()
	select {
	case err := <-wait:
		if !errors.Is(err, context.Canceled) {
			t.Fatal(err)
		}
	case <-time.After(time.Second):
		t.Fatal("waiting lane ignored cancel")
	}
	dataLanes.release()
	dataLanes.release()
}
func TestRangeFailureStopsOtherWorkersAndReturnsOriginalError(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	src := patternedData(8 * rangeChunkSize)
	out := &parallelProbe{data: make([]byte, len(src)), fail: true}
	var aborts atomic.Int32
	err := copyFileRanges(context.Background(), out, bytes.NewReader(src), 0, int64(len(src)), 4, nil, func() { aborts.Add(1) })
	if !errors.Is(err, io.ErrClosedPipe) || aborts.Load() != 1 {
		t.Fatal("lost original failure or did not abort once", err, aborts.Load())
	}
	dataLanes.mu.Lock()
	active := dataLanes.active
	dataLanes.mu.Unlock()
	if active != 0 {
		t.Fatal("file failed before its ranges drained")
	}
}

func TestSubMegabytePhotoAlsoUsesFourRanges(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source := patternedData(512*1024 + 31)
	out := &parallelProbe{data: make([]byte, len(source)), ready: make(chan struct{})}
	if err := copyFileRanges(context.Background(), out, bytes.NewReader(source), 0, int64(len(source)), 4, nil, nil); err != nil {
		t.Fatal(err)
	}
	if out.peak != 4 || !bytes.Equal(out.data, source) {
		t.Fatal("small photo did not split into four safe ranges", out.peak)
	}
}
