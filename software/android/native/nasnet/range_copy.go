package nasnet

import (
	"context"
	"io"
	"sync"
)

const rangeChunkSize = 1024 * 1024
const rangeMinimumSplitSize = 256 * 1024

// Foreground transfers and background backups share one bounded I/O budget.
// Four files with four range workers each still issue at most four data requests.
type dataLaneBudget struct {
	mu                  sync.Mutex
	limit, active, peak int
	changed             chan struct{}
}

var dataLanes = dataLaneBudget{limit: 2, changed: make(chan struct{})}
var rangeBuffers = sync.Pool{New: func() any { return make([]byte, rangeChunkSize) }}

func SetTransferParallelism(n int64) {
	if n < 1 {
		n = 1
	}
	if n > 4 {
		n = 4
	}
	dataLanes.mu.Lock()
	dataLanes.limit = int(n)
	close(dataLanes.changed)
	dataLanes.changed = make(chan struct{})
	dataLanes.mu.Unlock()
}
func transferParallelism() int {
	dataLanes.mu.Lock()
	defer dataLanes.mu.Unlock()
	return dataLanes.limit
}
func (b *dataLaneBudget) acquire(ctx context.Context) error {
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		b.mu.Lock()
		if b.active < b.limit {
			b.active++
			if b.active > b.peak {
				b.peak = b.active
			}
			b.mu.Unlock()
			return nil
		}
		changed := b.changed
		b.mu.Unlock()
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-changed:
		}
	}
}
func (b *dataLaneBudget) release() {
	b.mu.Lock()
	b.active--
	close(b.changed)
	b.changed = make(chan struct{})
	b.mu.Unlock()
}

// Acknowledged writes count toward progress, not speculative source reads.
// ReaderAt/WriterAt leave each other worker's file offset untouched.
func copyFileRanges(parent context.Context, destination io.WriterAt, source io.ReaderAt, start, length int64, workers int, progress func(int64), abort func()) error {
	if start < 0 || length < 0 || start > (1<<63-1)-length {
		return io.ErrUnexpectedEOF
	}
	if length == 0 {
		return parent.Err()
	}
	if workers < 1 {
		workers = 1
	}
	if workers > 4 {
		workers = 4
	}
	chunkSize := int64(rangeChunkSize)
	if perLane := (length-1)/int64(workers) + 1; perLane < chunkSize {
		chunkSize = perLane
	}
	if chunkSize < 64*1024 {
		chunkSize = 64 * 1024
	}
	if chunks := int((length-1)/chunkSize + 1); workers > chunks {
		workers = chunks
	}
	ctx, cancel := context.WithCancel(parent)
	defer cancel()
	type part struct {
		offset int64
		bytes  int
	}
	jobs := make(chan part)
	var wg sync.WaitGroup
	var once sync.Once
	var first error
	fail := func(err error) {
		once.Do(func() {
			first = err
			cancel()
			if abort != nil {
				abort()
			}
		})
	}
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for p := range jobs {
				if err := dataLanes.acquire(ctx); err != nil {
					fail(err)
					return
				}
				buffer := rangeBuffers.Get().([]byte)
				err := func() error {
					defer dataLanes.release()
					defer rangeBuffers.Put(buffer)
					if err := ctx.Err(); err != nil {
						return err
					}
					block := buffer[:p.bytes]
					n, err := source.ReadAt(block, p.offset)
					if err != nil && !(err == io.EOF && n == len(block)) {
						return err
					}
					if n != len(block) {
						return io.ErrUnexpectedEOF
					}
					n, err = destination.WriteAt(block, p.offset)
					if n > 0 && n <= len(block) && progress != nil {
						progress(int64(n))
					}
					if err != nil {
						return err
					}
					if n != len(block) {
						return io.ErrShortWrite
					}
					return nil
				}()
				if err != nil {
					fail(err)
					return
				}
			}
		}()
	}
send:
	for offset, end := start, start+length; offset < end; {
		n := chunkSize
		if end-offset < n {
			n = end - offset
		}
		select {
		case jobs <- part{offset, int(n)}:
			offset += n
		case <-ctx.Done():
			break send
		}
	}
	close(jobs)
	wg.Wait()
	if first != nil {
		return first
	}
	return ctx.Err()
}

// Pipes/cloud document providers may not support WriteAt. Keep their streaming
// path, while still sharing the global limit with seekable transfers.
func copySequentialLimited(ctx context.Context, destination io.Writer, source io.Reader) (int64, error) {
	if err := dataLanes.acquire(ctx); err != nil {
		return 0, err
	}
	defer dataLanes.release()
	buffer := rangeBuffers.Get().([]byte)
	defer rangeBuffers.Put(buffer)
	return io.CopyBuffer(destination, source, buffer)
}
