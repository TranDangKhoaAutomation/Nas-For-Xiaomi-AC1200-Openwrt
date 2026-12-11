// Package nasnet embeds Tailscale and SMB inside the Android app process.
package nasnet

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/netip"
	"os"
	"path"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/hirochachacha/go-smb2"
	"tailscale.com/envknob"
	"tailscale.com/tsnet"
)

var nodeMu sync.Mutex
var node *tsnet.Server
var nodeError string
var filesMu sync.RWMutex
var session *smb2.Session
var share *smb2.Share
var socket net.Conn
var activeHost, activeShare, activeRoute string
var transferred atomic.Int64
var transferTotal atomic.Int64
var transferStarted atomic.Int64
var transferActive atomic.Bool
var transferCancelMu sync.Mutex

type transferGroup struct {
	ctx    context.Context
	cancel context.CancelFunc
	users  int
}

var currentTransfer *transferGroup
var transferBatchesMu sync.Mutex
var transferBatches = map[string]context.CancelFunc{}

// Keep cancellation/progress alive between files, including tasks not yet started.
func BeginTransferBatch() (string, error) {
	id, err := randomToken()
	if err != nil {
		return "", err
	}
	_, finish := beginTransfer()
	transferBatchesMu.Lock()
	transferBatches[id] = finish
	transferBatchesMu.Unlock()
	return id, nil
}
func EndTransferBatch(id string) {
	transferBatchesMu.Lock()
	finish := transferBatches[id]
	delete(transferBatches, id)
	transferBatchesMu.Unlock()
	if finish != nil {
		finish()
	}
}

func encode(v any) string { b, _ := json.Marshal(v); return string(b) }

// Start starts the app's private Tailscale node. It never creates a VPN service.
func Start(directory string) (err error) {
	return start(directory, "khoa-nas-android")
}

// StartDesktop starts the same private, app-scoped tsnet node for the Windows
// desktop helper. It does not install or configure an OS VPN or service.
func StartDesktop(directory string) error {
	return start(directory, "mynas-windows")
}

// StartDesktopWithHostname permits a product-specific Tailscale device name.
func StartDesktopWithHostname(directory, hostname string) error {
	if strings.TrimSpace(hostname) == "" || len(hostname) > 63 || strings.ContainsAny(hostname, " /\\\t\r\n") {
		return errors.New("Tên thiết bị Tailscale không hợp lệ")
	}
	return start(directory, hostname)
}

func start(directory, hostname string) (err error) {
	nodeMu.Lock()
	defer nodeMu.Unlock()
	defer func() {
		if failure := recover(); failure != nil {
			err = fmt.Errorf("Khởi tạo Tailscale: %v", failure)
			nodeError = err.Error()
		}
	}()
	if node != nil {
		return nil
	}
	if directory == "" {
		return errors.New("Thiếu thư mục trạng thái ứng dụng")
	}
	if err := os.MkdirAll(directory, 0700); err != nil {
		return err
	}
	// Android has neither a writable working directory nor a normal HOME/tmp.
	// Tailscale's secondary loggers also consult TS_LOGS_DIR independently of Dir.
	temporary := filepath.Join(directory, "tmp")
	if err := os.MkdirAll(temporary, 0700); err != nil {
		return err
	}
	envknob.SetNoLogsNoSupport()
	envknob.Setenv("TS_LOGS_DIR", directory)
	os.Setenv("TMPDIR", temporary)
	s := &tsnet.Server{Dir: directory, Hostname: hostname, Logf: func(string, ...any) {}, UserLogf: func(string, ...any) {}}
	if err := s.Start(); err != nil {
		nodeError = err.Error()
		return err
	}
	node = s
	nodeError = ""
	return nil
}

// State returns connection metadata. Auth URLs are requested separately.
func State() string {
	nodeMu.Lock()
	s, last := node, nodeError
	nodeMu.Unlock()
	if s == nil {
		return encode(map[string]any{"state": "Stopped", "error": last, "scope": ""})
	}
	lc, err := s.LocalClient()
	if err != nil {
		return encode(map[string]any{"state": "Error", "error": err.Error(), "scope": ""})
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	st, err := lc.StatusWithoutPeers(ctx)
	if err != nil {
		return encode(map[string]any{"state": "Error", "error": err.Error(), "scope": ""})
	}
	ips := []string{}
	for _, ip := range st.TailscaleIPs {
		ips = append(ips, ip.String())
	}
	return encode(map[string]any{"state": st.BackendState, "ips": ips, "scope": tailnetScope(st)})
}

// LoginURL starts interactive authentication; callers must never log this URL.
func LoginURL() (string, error) {
	nodeMu.Lock()
	s := node
	nodeMu.Unlock()
	if s == nil {
		return "", errors.New("Hãy bật kết nối từ xa trước")
	}
	lc, err := s.LocalClient()
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if st, e := lc.StatusWithoutPeers(ctx); e == nil && st.BackendState == "Running" {
		return "", nil
	}
	if err = lc.StartLoginInteractive(ctx); err != nil {
		return "", err
	}
	for range 30 {
		st, e := lc.StatusWithoutPeers(ctx)
		if e == nil && st.AuthURL != "" {
			return st.AuthURL, nil
		}
		if e == nil && st.BackendState == "Running" {
			return "", nil
		}
		select {
		case <-ctx.Done():
			return "", ctx.Err()
		case <-time.After(250 * time.Millisecond):
		}
	}
	return "", errors.New("Chưa lấy được trang đăng nhập Tailscale")
}

func Logout() error {
	return stopNode(true)
}

// StopDesktop closes the private node while preserving its local auth state.
func StopDesktop() error { return stopNode(false) }

func stopNode(logout bool) error {
	CancelConnection()
	Disconnect()
	nodeMu.Lock()
	s := node
	if s == nil {
		nodeMu.Unlock()
		return nil
	}
	var err error
	if logout {
		lc, e := s.LocalClient()
		if e == nil {
			ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
			err = lc.Logout(ctx)
			cancel()
		} else {
			err = e
		}
	}
	closeErr := s.Close()
	node = nil
	nodeMu.Unlock()
	if err != nil {
		return err
	}
	return closeErr
}

func validateHost(host string) (string, error) {
	ip, err := netip.ParseAddr(strings.TrimSpace(host))
	if err != nil || !ip.Is4() {
		return "", errors.New("Nhập địa chỉ IPv4 LAN hoặc Tailscale")
	}
	tail := netip.MustParsePrefix("100.64.0.0/10").Contains(ip)
	if !ip.IsPrivate() && !tail {
		return "", errors.New("Chỉ dùng địa chỉ LAN hoặc Tailscale")
	}
	return ip.String(), nil
}

func dial(ctx context.Context, host string, port string, remote bool) (net.Conn, error) {
	h, err := validateHost(host)
	if err != nil {
		return nil, err
	}
	target := net.JoinHostPort(h, port)
	if !remote {
		return (&net.Dialer{Timeout: 15 * time.Second}).DialContext(ctx, "tcp", target)
	}
	nodeMu.Lock()
	s := node
	nodeMu.Unlock()
	if s == nil {
		return nil, errors.New("Tailscale trong ứng dụng chưa được kết nối")
	}
	lc, err := s.LocalClient()
	if err != nil {
		return nil, err
	}
	state, err := lc.StatusWithoutPeers(ctx)
	if err != nil {
		return nil, err
	}
	if state.BackendState != "Running" {
		return nil, errors.New("Hãy đăng nhập Tailscale trong ứng dụng trước")
	}
	destination := netip.MustParseAddr(h)
	d := s.Sys().Dialer.Get()
	if d.UseNetstackForIP == nil || !d.UseNetstackForIP(destination) || d.NetstackDialTCP == nil {
		return nil, errors.New("Router chưa có đường kết nối trong mạng Tailscale này")
	}
	// tsnet.Dial can use the OS for destinations without a tailnet route. Call
	// its configured userspace TCP dialer directly so remote mode cannot leak
	// SMB or router credentials onto an unrelated system/LAN/VPN route.
	endpoint, err := netip.ParseAddrPort(target)
	if err != nil {
		return nil, err
	}
	return d.NetstackDialTCP(ctx, endpoint)
}

func disconnectLocked() error {
	if err := stopMediaLocked(); err != nil {
		return err
	}
	closeSourceSharesLocked()
	if socket != nil {
		socket.SetDeadline(time.Now().Add(3 * time.Second))
	}
	if share != nil {
		share.Umount()
		share = nil
	}
	if session != nil {
		session.Logoff()
		session = nil
	}
	if socket != nil {
		socket.Close()
		socket = nil
	}
	activeShare = ""
	activeHost = ""
	activeRoute = ""
	return nil
}
func Disconnect() error {
	CancelTransfer()
	filesMu.Lock()
	defer filesMu.Unlock()
	return disconnectLocked()
}

// Connect authenticates SMB and discovers actual shares. Password is not saved here.
func Connect(host, user, password, domain string, remote bool) (string, error) {
	op := beginConnectionOperation(15 * time.Second)
	defer op.finish()
	ctx := op.ctx
	if err := lockConnection(ctx); err != nil {
		return "", connectionError(ctx, err)
	}
	defer filesMu.Unlock()
	if err := disconnectLocked(); err != nil {
		return "", err
	}
	if strings.TrimSpace(user) == "" {
		return "", errors.New("Nhập tài khoản SMB")
	}
	conn, err := dial(ctx, host, "445", remote)
	if err != nil {
		return "", connectionError(ctx, err)
	}
	if err = op.bind(conn); err != nil {
		return "", connectionError(ctx, err)
	}
	// Require verified signatures. Remote traffic also travels inside the app's
	// encrypted Tailscale transport. Negotiate the highest supported SMB dialect.
	d := &smb2.Dialer{Negotiator: smb2.Negotiator{RequireMessageSigning: true}, Initiator: &smb2.NTLMInitiator{User: strings.TrimSpace(user), Password: password, Domain: strings.TrimSpace(domain)}}
	ss, err := d.DialContext(ctx, conn)
	password = ""
	if err != nil {
		conn.Close()
		var transport *smb2.TransportError
		var network net.Error
		if ctx.Err() != nil || errors.As(err, &transport) || errors.As(err, &network) {
			return "", connectionError(ctx, err)
		}
		return "", errors.New("Không đăng nhập được SMB. Kiểm tra tài khoản và mật khẩu.")
	}
	names, err := ss.WithContext(ctx).ListSharenames()
	if err != nil {
		ss.WithContext(ctx).Logoff()
		conn.Close()
		return "", connectionError(ctx, err)
	}
	out := []string{}
	for _, n := range names {
		if !strings.HasSuffix(n, "$") {
			out = append(out, n)
		}
	}
	sort.Strings(out)
	if err = op.preserve(); err != nil {
		return "", connectionError(ctx, err)
	}
	session = ss
	socket = conn
	activeHost = strings.TrimSpace(host)
	activeRoute = "lan"
	if remote {
		activeRoute = "embedded"
	}
	return encode(map[string]any{"shares": out, "route": activeRoute}), nil
}

func Mount(name string) (string, error) {
	op := beginConnectionOperation(15 * time.Second)
	defer op.finish()
	ctx := op.ctx
	if err := lockConnection(ctx); err != nil {
		return "", connectionError(ctx, err)
	}
	defer filesMu.Unlock()
	if session == nil {
		return "", errors.New("Chưa kết nối SMB")
	}
	if name == "" || strings.ContainsAny(name, "\\/\x00") {
		return "", errors.New("Tên thư mục chia sẻ không hợp lệ")
	}
	if socket != nil {
		if err := op.bind(socket); err != nil {
			return "", connectionError(ctx, err)
		}
	}
	if err := stopMediaLocked(); err != nil {
		return "", err
	}
	if share != nil {
		share.Umount()
		share = nil
	}
	fs, err := session.WithContext(ctx).Mount(name)
	if err != nil {
		if ctx.Err() == nil {
			op.preserve()
		}
		return "", connectionError(ctx, err)
	}
	share = fs.WithContext(context.Background())
	activeShare = name
	result, err := listLocked("", ctx)
	if err != nil {
		if ctx.Err() == nil {
			op.preserve()
		}
		return "", connectionError(ctx, err)
	}
	if err = op.preserve(); err != nil {
		return "", connectionError(ctx, err)
	}
	return result, nil
}

func cleanPath(p string, rootAllowed bool) (string, error) {
	p = strings.ReplaceAll(p, "\\", "/")
	if strings.ContainsRune(p, 0) || strings.HasPrefix(p, "/") {
		return "", errors.New("Đường dẫn không hợp lệ")
	}
	for _, part := range strings.Split(p, "/") {
		if part == ".." {
			return "", errors.New("Đường dẫn vượt ngoài thư mục chia sẻ")
		}
	}
	p = path.Clean(p)
	if p == "." {
		p = ""
	}
	if p == "" && !rootAllowed {
		return "", errors.New("Không thao tác trên gốc thư mục chia sẻ")
	}
	return strings.ReplaceAll(p, "/", "\\"), nil
}

func listLocked(p string, ctx context.Context) (string, error) {
	if share == nil {
		return "", errors.New("Chưa chọn thư mục chia sẻ")
	}
	p, err := cleanPath(p, true)
	if err != nil {
		return "", err
	}
	fs := share.WithContext(ctx)
	items, err := fs.ReadDir(p)
	if err != nil {
		return "", err
	}
	entries := []map[string]any{}
	for _, item := range items {
		if item.Name() == "." || item.Name() == ".." {
			continue
		}
		if strings.EqualFold(item.Name(), ".mynas-metadata") {
			continue
		}
		if p == "" && strings.EqualFold(item.Name(), trashRoot) && (trashStore{smbTrashFilesystem{fs}}).owned() {
			continue
		}
		entries = append(entries, map[string]any{"name": item.Name(), "directory": item.IsDir(), "size": item.Size(), "modified": item.ModTime().Unix()})
	}
	sort.Slice(entries, func(i, j int) bool {
		a, b := entries[i], entries[j]
		if a["directory"] != b["directory"] {
			return a["directory"].(bool)
		}
		return strings.ToLower(a["name"].(string)) < strings.ToLower(b["name"].(string))
	})
	result := map[string]any{"entries": entries, "share": activeShare, "host": activeHost, "route": activeRoute}
	if space, e := fs.Statfs(""); e == nil {
		allocationSize := space.FragmentSize() * space.BlockSize()
		result["total"] = space.TotalBlockCount() * allocationSize
		result["available"] = space.AvailableBlockCount() * allocationSize
	}
	return encode(result), nil
}
func List(p string) (string, error) {
	ctx, c := context.WithTimeout(context.Background(), 20*time.Second)
	defer c()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	return listLocked(p, ctx)
}

// Stat returns metadata for one file within the currently mounted share.
func Stat(p string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	if share == nil {
		return "", errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(p, false)
	if err != nil {
		return "", err
	}
	info, err := share.WithContext(ctx).Stat(p)
	if err != nil {
		return "", err
	}
	return encode(map[string]any{"name": info.Name(), "directory": info.IsDir(), "size": info.Size(), "modified": info.ModTime().Unix()}), nil
}

// A bounded metadata read detects an expired foreground session before opening
// a viewer. Retrying this probe never repeats a write or deletion.
func ProbeFile(p string) error {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(p, false)
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	_, err = share.WithContext(ctx).Stat(p)
	return err
}

func Mkdir(p string) error {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(p, false)
	if err != nil {
		return err
	}
	ctx, c := context.WithTimeout(context.Background(), 20*time.Second)
	defer c()
	return share.WithContext(ctx).Mkdir(p, 0700)
}
func Rename(from, to string) error {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	a, err := cleanPath(from, false)
	if err != nil {
		return err
	}
	b, err := cleanPath(to, false)
	if err != nil {
		return err
	}
	ctx, c := context.WithTimeout(context.Background(), 20*time.Second)
	defer c()
	release, err := beginPathActivity(fileScope(activeHost, activeShare), false, a, b)
	if err != nil {
		return err
	}
	defer release()
	if err := revokeMediaPathLocked(ctx, a); err != nil {
		return err
	}
	return share.WithContext(ctx).Rename(a, b)
}
func Remove(p string) error {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(p, false)
	if err != nil {
		return err
	}
	ctx, c := context.WithTimeout(context.Background(), 20*time.Second)
	defer c()
	release, err := beginPathActivity(fileScope(activeHost, activeShare), false, p)
	if err != nil {
		return err
	}
	defer release()
	if err := revokeMediaPathLocked(ctx, p); err != nil {
		return err
	}
	return share.WithContext(ctx).Remove(p) // no recursive deletion
}

// Called only after the UI explicitly confirms deleting a folder's contents.
func RemoveTree(p string) error {
	p, err := cleanPath(p, false)
	if err != nil {
		return err
	}
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	release, err := beginPathActivity(fileScope(activeHost, activeShare), false, p)
	if err != nil {
		return err
	}
	defer release()
	if err := revokeMediaPathLocked(ctx, p); err != nil {
		return err
	}
	return share.WithContext(ctx).RemoveAll(p)
}

// DownloadFD owns the duplicated Android destination descriptor. It streams
// directly into the folder chosen by the user, without a full cache copy.
func DownloadFD(remotePath string, fd int64) error {
	out := os.NewFile(uintptr(fd), "nas-download")
	if out == nil {
		return errors.New("Chưa mở được tệp đích")
	}
	closed := false
	defer func() {
		if !closed {
			out.Close()
		}
	}()
	p, err := cleanPath(remotePath, false)
	if err != nil {
		return err
	}
	filesMu.RLock()
	defer filesMu.RUnlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	groupCtx, finish := beginTransfer()
	defer finish()
	ctx, cancel := context.WithCancel(groupCtx)
	defer cancel()
	stopClosing := context.AfterFunc(ctx, func() { _ = out.Close() })
	defer stopClosing()
	in, err := share.WithContext(ctx).Open(p)
	if err != nil {
		return connectionError(groupCtx, err)
	}
	defer in.Close()
	info, err := in.Stat()
	if err != nil {
		return connectionError(groupCtx, err)
	}
	if info.IsDir() {
		return errors.New("Hãy mở thư mục để chọn các tệp cần tải")
	}
	transferTotal.Add(info.Size())
	var copied int64
	if _, seekErr := out.Seek(0, io.SeekCurrent); seekErr == nil {
		err = copyFileRanges(ctx, out, in, 0, info.Size(), transferParallelism(), func(n int64) { transferred.Add(n) }, cancel)
		if err == nil {
			copied = info.Size()
		}
	} else {
		copied, err = copySequentialLimited(ctx, counterWriter{out}, io.LimitReader(in, info.Size()))
	}
	if err != nil {
		return connectionError(groupCtx, err)
	}
	if copied != info.Size() {
		return io.ErrUnexpectedEOF
	}
	after, err := in.Stat()
	if err != nil {
		return connectionError(groupCtx, err)
	}
	if after.Size() != info.Size() || !after.ModTime().Equal(info.ModTime()) {
		return errors.New("Tệp NAS đã thay đổi khi tải xuống. Hãy thử lại")
	}
	err = out.Close()
	closed = true
	return err
}

type counterWriter struct{ writer io.Writer }

func (w counterWriter) Write(p []byte) (int, error) {
	n, e := w.writer.Write(p)
	transferred.Add(int64(n))
	return n, e
}
func beginTransfer() (context.Context, context.CancelFunc) {
	transferCancelMu.Lock()
	if currentTransfer == nil {
		ctx, cancel := context.WithCancel(context.Background())
		currentTransfer = &transferGroup{ctx: ctx, cancel: cancel}
		transferred.Store(0)
		transferTotal.Store(0)
		transferStarted.Store(time.Now().UnixMilli())
		transferActive.Store(true)
	}
	g := currentTransfer
	g.users++
	transferCancelMu.Unlock()
	var once sync.Once
	return g.ctx, func() {
		once.Do(func() {
			transferCancelMu.Lock()
			defer transferCancelMu.Unlock()
			g.users--
			if g.users == 0 && currentTransfer == g {
				currentTransfer = nil
				transferActive.Store(false)
				g.cancel()
			}
		})
	}
}
func TransferState() string {
	done := transferred.Load()
	speed := int64(0)
	if elapsed := time.Now().UnixMilli() - transferStarted.Load(); elapsed > 0 && transferActive.Load() {
		speed = done * 1000 / elapsed
	}
	return encode(map[string]any{"done": done, "total": transferTotal.Load(), "active": transferActive.Load(), "speed": speed})
}
func CancelTransfer() {
	transferCancelMu.Lock()
	defer transferCancelMu.Unlock()
	if currentTransfer != nil {
		currentTransfer.cancel()
	}
}

func Download(remotePath, destination string) error {
	filesMu.RLock()
	defer filesMu.RUnlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(remotePath, false)
	if err != nil {
		return err
	}
	groupCtx, finish := beginTransfer()
	defer finish()
	ctx, cancel := context.WithCancel(groupCtx)
	defer cancel()
	in, err := share.WithContext(ctx).Open(p)
	if err != nil {
		return err
	}
	defer in.Close()
	stat, err := in.Stat()
	if err != nil {
		return err
	}
	transferTotal.Add(stat.Size())
	out, err := os.OpenFile(destination, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	// Bound reads to the file-size snapshot and hide File.WriteTo, which would
	// otherwise bypass our streaming buffer and request multi-megabyte reads.
	copyErr := copyFileRanges(ctx, out, in, 0, stat.Size(), transferParallelism(), func(n int64) { transferred.Add(n) }, cancel)
	if copyErr == nil {
		after, e := in.Stat()
		if e != nil {
			copyErr = e
		} else if after.Size() != stat.Size() || !after.ModTime().Equal(stat.ModTime()) {
			copyErr = errors.New("Tệp NAS đã thay đổi khi tải xuống. Hãy thử lại")
		}
	}
	closeErr := out.Close()
	if copyErr != nil {
		os.Remove(destination)
		return copyErr
	}
	return closeErr
}
func Upload(source, remotePath string) error {
	filesMu.RLock()
	defer filesMu.RUnlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(remotePath, false)
	if err != nil {
		return err
	}
	in, err := os.Open(source)
	if err != nil {
		return err
	}
	defer in.Close()
	groupCtx, finish := beginTransfer()
	defer finish()
	ctx, cancel := context.WithCancel(groupCtx)
	defer cancel()
	info, err := in.Stat()
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() {
		return errors.New("Chọn một tệp thông thường để tải lên")
	}
	transferTotal.Add(info.Size())
	token, err := randomToken()
	if err != nil {
		return err
	}
	temporary := path.Join(path.Dir(strings.ReplaceAll(p, "\\", "/")), ".mynas-upload-"+token+".part")
	fs := share.WithContext(ctx)
	if _, err := fs.Stat(p); err == nil {
		return os.ErrExist
	} else if !os.IsNotExist(normalizeBackupStatError(p, err)) {
		return err
	}
	out, err := fs.OpenFile(temporary, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		share.WithContext(cleanup).Remove(temporary)
	}()
	// Hide os.File.WriteTo, whose generic fallback would ignore this buffer and
	// send 32 KiB writes, paying a network round trip for every tiny block.
	copyErr := copyFileRanges(ctx, out, in, 0, info.Size(), transferParallelism(), func(n int64) { transferred.Add(n) }, cancel)
	if copyErr == nil {
		copyErr = out.Sync()
	}
	closeErr := out.Close()
	if copyErr != nil {
		return connectionError(groupCtx, copyErr)
	}
	if closeErr != nil {
		return closeErr
	}
	after, err := in.Stat()
	if err != nil {
		return err
	}
	if after.Size() != info.Size() || !after.ModTime().Equal(info.ModTime()) {
		return errors.New("Tệp nguồn đã thay đổi trong lúc tải lên. Hãy thử lại")
	}
	// SMB Rename has ReplaceIfExists=0: concurrent uploads never overwrite a target.
	return fs.Rename(temporary, p)
}

// RouterRequest only calls the configured router's ubus endpoint, without redirects.
func RouterRequest(host, body string, remote bool) (string, error) {
	h, err := validateHost(host)
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	transport := &http.Transport{DialContext: func(c context.Context, network, addr string) (net.Conn, error) { return dial(c, h, "80", remote) }}
	defer transport.CloseIdleConnections()
	client := &http.Client{Transport: transport, CheckRedirect: func(*http.Request, []*http.Request) error {
		return errors.New("Không theo chuyển hướng đăng nhập")
	}}
	request, err := http.NewRequestWithContext(ctx, "POST", "http://"+h+"/ubus", strings.NewReader(body))
	if err != nil {
		return "", err
	}
	request.Header.Set("Content-Type", "application/json")
	response, err := client.Do(request)
	if err != nil {
		return "", err
	}
	defer response.Body.Close()
	data, err := io.ReadAll(io.LimitReader(response.Body, 4*1024*1024))
	if err != nil {
		return "", err
	}
	if response.StatusCode != 200 {
		return "", fmt.Errorf("Router trả HTTP %d", response.StatusCode)
	}
	return string(data), nil
}
