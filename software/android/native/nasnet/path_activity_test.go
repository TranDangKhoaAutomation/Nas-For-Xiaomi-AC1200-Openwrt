package nasnet

import (
	"context"
	"testing"
	"time"
)

func TestBackupWriteAndDeleteExcludeOnlyOverlappingPaths(t *testing.T) {
	release, err := beginPathActivity("nas/share", true, `Backup\photo.jpg`, `Backup\.partial`)
	if err != nil {
		t.Fatal(err)
	}
	defer release()
	for _, p := range []string{`Backup`, `Backup\photo.jpg`, `backup\.partial`} {
		if end, e := beginPathActivity("nas/share", false, p); e == nil {
			end()
			t.Fatal("allowed mutation of active backup", p)
		}
	}
	for _, c := range []struct{ scope, p string }{{"other/share", `Backup`}, {"nas/other", `Backup`}, {"nas/share", `Backup2`}, {"nas/share", `Backup\other.jpg`}} {
		end, e := beginPathActivity(c.scope, false, c.p)
		if e != nil {
			t.Fatal("blocked unrelated path", e)
		}
		end()
	}
	release()
	end, e := beginPathActivity("nas/share", false, `Backup`)
	if e != nil {
		t.Fatal(e)
	}
	defer end()
	if unlock, e := beginPathActivity("nas/share", true, `Backup\new.jpg`); e == nil {
		unlock()
		t.Fatal("backup recreated deleting folder")
	}
}

func TestMutationCancelsOnlyItsMediaAndWaitsForClose(t *testing.T) {
	filesMu.Lock()
	defer filesMu.Unlock()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	unrelated, keep := context.WithCancel(context.Background())
	defer keep()
	request := &activeMediaRequest{path: `Backup\photo.jpg`, cancel: cancel, done: make(chan struct{})}
	other := &activeMediaRequest{path: `Backup2\movie.mp4`, cancel: keep, done: make(chan struct{})}
	mediaMu.Lock()
	mediaPaths = map[string]string{"one": request.path, "two": other.path}
	mediaRequests[request] = struct{}{}
	mediaRequests[other] = struct{}{}
	mediaMu.Unlock()
	closed := make(chan struct{})
	go func() { <-ctx.Done(); time.Sleep(20 * time.Millisecond); close(closed); close(request.done) }()
	wait, stop := context.WithTimeout(context.Background(), time.Second)
	defer stop()
	if e := revokeMediaPathLocked(wait, `backup`); e != nil {
		t.Fatal(e)
	}
	select {
	case <-closed:
	default:
		t.Fatal("returned before handle close")
	}
	if unrelated.Err() != nil {
		t.Fatal("stopped unrelated video")
	}
	mediaMu.Lock()
	defer mediaMu.Unlock()
	if _, ok := mediaPaths["one"]; ok {
		t.Fatal("target URL still usable")
	}
	if _, ok := mediaPaths["two"]; !ok {
		t.Fatal("unrelated URL revoked")
	}
	delete(mediaRequests, request)
	delete(mediaRequests, other)
	mediaPaths = map[string]string{}
}
