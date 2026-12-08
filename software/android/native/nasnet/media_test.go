package nasnet

import (
	"bytes"
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/hirochachacha/go-smb2"
)

func TestFileReadLockHonorsDeadlineWhileWriterWaits(t *testing.T) {
	filesMu.Lock()
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Millisecond)
	err := lockFilesRead(ctx)
	cancel()
	filesMu.Unlock()
	if !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("expected lock deadline, got %v", err)
	}
}

func TestMediaRangesAndSeeking(t *testing.T) {
	data := bytes.Repeat([]byte("0123456789"), 300000)
	for _, c := range []struct {
		method, rng string
		status      int
		want        []byte
	}{
		{"GET", "bytes=100-199", 206, data[100:200]},
		{"GET", "bytes=-20", 206, data[len(data)-20:]},
		{"HEAD", "", 200, nil},
		{"GET", "bytes=9000000-", 416, nil},
	} {
		r := httptest.NewRequest(c.method, "http://127.0.0.1/test", nil)
		if c.rng != "" {
			r.Header.Set("Range", c.rng)
		}
		w := httptest.NewRecorder()
		serveMediaContent(w, r, "clip.mp4", time.Unix(1, 0), bytes.NewReader(data), int64(len(data)))
		if w.Code != c.status {
			t.Fatalf("range %s returned %d", c.rng, w.Code)
		}
		if c.status != 416 && !bytes.Equal(w.Body.Bytes(), c.want) {
			t.Fatal("range returned wrong bytes")
		}
	}
	r := newBufferedSeeker(bytes.NewReader(data), int64(len(data)))
	first := make([]byte, 17)
	io.ReadFull(r, first)
	if pos, err := r.Seek(8, io.SeekCurrent); err != nil || pos != 25 {
		t.Fatal("buffered current offset incorrect")
	}
	got := make([]byte, 12)
	io.ReadFull(r, got)
	if !bytes.Equal(got, data[25:37]) {
		t.Fatal("seek returned wrong bytes")
	}
}

func TestReadOnlyOperationsJoinActiveFileRead(t *testing.T) {
	filesMu.Lock()
	previous := share
	share = nil
	filesMu.Unlock()
	t.Cleanup(func() {
		StopMedia()
		filesMu.Lock()
		share = previous
		filesMu.Unlock()
	})

	// A held read lock models the lock owned by an in-progress upload/download.
	filesMu.RLock()
	listDone := make(chan error, 1)
	statDone := make(chan error, 1)
	go func() { _, err := List(""); listDone <- err }()
	go func() { _, err := Stat("file.txt"); statDone <- err }()
	for _, check := range []struct {
		name string
		done <-chan error
		want string
	}{{"list", listDone, "Chưa chọn thư mục chia sẻ"}, {"stat", statDone, "Chưa kết nối NAS"}} {
		select {
		case err := <-check.done:
			if err == nil || err.Error() != check.want {
				filesMu.RUnlock()
				t.Fatalf("%s returned %v", check.name, err)
			}
		case <-time.After(time.Second):
			filesMu.RUnlock()
			t.Fatalf("%s blocked behind an active file read", check.name)
		}
	}
	filesMu.RUnlock()
}

func TestMediaURLAndStopMediaDoNotWaitForBackupReadLock(t *testing.T) {
	StopMedia()
	filesMu.Lock()
	previous := share
	fakeShare := &smb2.Share{}
	share = fakeShare
	filesMu.Unlock()
	t.Cleanup(func() {
		StopMedia()
		filesMu.Lock()
		share = previous
		filesMu.Unlock()
	})

	// Hold the same shared lock a long SMB transfer holds for its duration.
	filesMu.RLock()
	created := make(chan struct {
		url string
		err error
	}, 1)
	go func() {
		url, err := MediaURL("clip.mp4")
		created <- struct {
			url string
			err error
		}{url, err}
	}()
	var result struct {
		url string
		err error
	}
	select {
	case result = <-created:
	case <-time.After(time.Second):
		filesMu.RUnlock()
		t.Fatal("MediaURL blocked behind an active file read")
	}
	if result.err != nil || !strings.HasPrefix(result.url, "http://127.0.0.1:") {
		filesMu.RUnlock()
		t.Fatalf("MediaURL returned %q, %v", result.url, result.err)
	}

	stopped := make(chan struct{})
	go func() { StopMedia(); close(stopped) }()
	select {
	case <-stopped:
	case <-time.After(time.Second):
		filesMu.RUnlock()
		t.Fatal("StopMedia blocked behind an active file read")
	}
	if share != fakeShare {
		filesMu.RUnlock()
		t.Fatal("StopMedia disconnected the SMB share")
	}
	mediaMu.Lock()
	paths, server := len(mediaPaths), mediaServer
	mediaMu.Unlock()
	filesMu.RUnlock()
	if paths != 0 || server != nil {
		t.Fatal("StopMedia did not revoke the loopback viewer")
	}
}

func TestMediaURLsRequireSessionAndAreRevoked(t *testing.T) {
	if _, err := MediaURL("file.mp4"); err == nil {
		t.Fatal("unauthenticated media URL created")
	}
	mediaMu.Lock()
	mediaToken = "test-token"
	mediaPaths = map[string]string{"id": "private.mp4"}
	mediaMu.Unlock()
	defer func() { filesMu.Lock(); stopMediaLocked(); filesMu.Unlock() }()
	for _, requestPath := range []string{"/wrong/id", "/test-token/unknown", "/test-token/../../etc/passwd"} {
		w := httptest.NewRecorder()
		serveMedia(w, httptest.NewRequest(http.MethodGet, "http://127.0.0.1"+requestPath, nil))
		if w.Code != 404 {
			t.Fatal("unauthorized media request was accepted")
		}
	}
	filesMu.Lock()
	stopMediaLocked()
	filesMu.Unlock()
	w := httptest.NewRecorder()
	serveMedia(w, httptest.NewRequest(http.MethodGet, "http://127.0.0.1/test-token/id", nil))
	if w.Code != 404 {
		t.Fatal("old capability still worked")
	}
}

type measuredReader struct {
	*bytes.Reader
	reads []int
}

func (r *measuredReader) ReadAt(p []byte, offset int64) (int, error) {
	r.reads = append(r.reads, len(p))
	return r.Reader.ReadAt(p, offset)
}

func TestKnownMediaHEADAndSmallRangeDoNotReadMegabytesToSniffType(t *testing.T) {
	data := bytes.Repeat([]byte("test-video-data"), 300000)
	for _, method := range []string{"HEAD", "GET"} {
		source := &measuredReader{Reader: bytes.NewReader(data)}
		request := httptest.NewRequest(method, "http://127.0.0.1/test", nil)
		if method == "GET" {
			request.Header.Set("Range", "bytes=0-4095")
		}
		response := httptest.NewRecorder()
		serveMediaContent(response, request, "clip.mp4", time.Unix(1, 0), source, int64(len(data)))
		if response.Header().Get("Content-Type") != "video/mp4" {
			t.Fatal("missing video MIME type")
		}
		if method == "HEAD" && len(source.reads) != 0 {
			t.Fatal("HEAD read file payload", source.reads)
		}
		if method == "GET" && (len(source.reads) != 1 || source.reads[0] > 64*1024) {
			t.Fatal("startup read amplified", source.reads)
		}
	}
}

func TestMediaReadGrowsOnlyAfterInitialDataAndResetsOnSeek(t *testing.T) {
	data := bytes.Repeat([]byte("video"), 600000)
	source := &measuredReader{Reader: bytes.NewReader(data)}
	reader := newBufferedSeeker(source, int64(len(data)))
	got, err := io.ReadAll(reader)
	if err != nil || !bytes.Equal(got, data) {
		t.Fatal("sequential stream differs")
	}
	if source.reads[0] != mediaInitialReadAhead {
		t.Fatal("initial read too large", source.reads[0])
	}
	grew := false
	for _, size := range source.reads {
		if size > mediaMaxReadAhead {
			t.Fatal("read budget exceeded", size)
		}
		if size == mediaMaxReadAhead {
			grew = true
		}
	}
	if !grew {
		t.Fatal("sequential throughput buffer never grew")
	}
	reader.Seek(1024, io.SeekStart)
	reader.Read(make([]byte, 16))
	if source.reads[len(source.reads)-1] != mediaInitialReadAhead {
		t.Fatal("seek did not reset startup read size")
	}
}
