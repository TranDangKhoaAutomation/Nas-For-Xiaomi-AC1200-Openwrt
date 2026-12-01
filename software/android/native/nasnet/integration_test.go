package nasnet

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// This opt-in test uses only a disposable share on router RAM, never real NAS data.
func TestDisposableSMBShare(t *testing.T) {
	location := os.Getenv("KHOANAS_TEST_CREDENTIAL_FILE")
	if location == "" {
		t.Skip("No disposable SMB fixture configured")
	}
	raw, err := os.ReadFile(location)
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		User     string `json:"user"`
		Password string `json:"password"`
	}
	if err = json.Unmarshal(raw, &fixture); err != nil {
		t.Fatal(err)
	}
	host := os.Getenv("KHOANAS_TEST_HOST")
	if host == "" {
		host = "192.168.1.1"
	}
	if _, err = Connect(host, fixture.User, fixture.Password, "", false); err != nil {
		t.Fatal("connect:", err)
	}
	defer Disconnect()
	if _, err = Mount("KHOANAS_TEST"); err != nil {
		t.Fatal("mount:", err)
	}
	initial := fmt.Sprintf("native-%d", time.Now().UnixNano())
	renamed := initial + "-renamed"
	defer func() {
		Remove(renamed + "/backup.jpg")
		Remove(renamed + "/roundtrip.txt")
		Remove(renamed)
		Remove(initial)
	}()
	if err = Mkdir(initial); err != nil {
		t.Fatal(err)
	}
	if err = Rename(initial, renamed); err != nil {
		t.Fatal(err)
	}
	local := t.TempDir()
	source, target := filepath.Join(local, "source.txt"), filepath.Join(local, "target.txt")
	content := append(bytes.Repeat([]byte("Khoa NAS native SMB round-trip\n"), 16384), []byte("end")...)
	if err = os.WriteFile(source, content, 0600); err != nil {
		t.Fatal(err)
	}
	if err = Upload(source, renamed+"/roundtrip.txt"); err != nil {
		t.Fatal(err)
	}
	if err = Upload(source, renamed+"/roundtrip.txt"); err == nil {
		t.Fatal("overwrote existing file")
	}
	if err = Download(renamed+"/roundtrip.txt", target); err != nil {
		t.Fatal(err)
	}
	result, err := os.ReadFile(target)
	if err != nil || string(result) != string(content) {
		t.Fatal("round-trip mismatch")
	}
	// Exercise backup over an independent real SMB session while the browser stays connected.
	id, err := BackupStart(host, fixture.User, fixture.Password, "KHOANAS_TEST", false)
	if err != nil {
		t.Fatal("backup connect:", err)
	}
	defer BackupStop(id)
	backupMu.Lock()
	b := backups[id]
	backupMu.Unlock()
	input, err := os.Open(source)
	if err != nil {
		t.Fatal(err)
	}
	defer input.Close()
	if _, err = uploadBackupSource(b, input, renamed+"/backup.jpg", int64(len(content))); err != nil {
		t.Fatal("backup:", err)
	}
	if skipped, err := uploadBackupSource(b, input, renamed+"/backup.jpg", int64(len(content))); err != nil || !strings.Contains(skipped, "true") {
		t.Fatal("backup duplicate handling", err)
	}
	backupTarget := filepath.Join(local, "backup-target.txt")
	if err = Download(renamed+"/backup.jpg", backupTarget); err != nil {
		t.Fatal("browser lost its session:", err)
	}
	result, err = os.ReadFile(backupTarget)
	if err != nil || !bytes.Equal(result, content) {
		t.Fatal("backup bytes differ")
	}
	original, err := os.ReadFile(source)
	if err != nil || !bytes.Equal(original, content) {
		t.Fatal("backup changed source")
	}
	if err = Remove(renamed + "/backup.jpg"); err != nil {
		t.Fatal(err)
	}
	if err = Remove(renamed + "/roundtrip.txt"); err != nil {
		t.Fatal(err)
	}
	if err = Remove(renamed); err != nil {
		t.Fatal(err)
	}
}
