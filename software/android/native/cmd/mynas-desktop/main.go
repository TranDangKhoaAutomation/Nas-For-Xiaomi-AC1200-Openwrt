// mynas-desktop is the private Go networking/SMB child bundled by the Windows
// My Nas application. Its only protocol is bounded JSON Lines on stdio.
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"os"
	"strings"
	"sync"

	"github.com/TranDangKhoaAutomation/khoa-nas-mobile/nasnet"
)

const maxLine = 1 << 20
const maxInFlight = 8

type request struct {
	ID     int64           `json:"id"`
	Method string          `json:"method"`
	Params json.RawMessage `json:"params"`
}
type response struct {
	ID     int64  `json:"id"`
	Result any    `json:"result"`
	Error  string `json:"error,omitempty"`
}

type params struct {
	StateDir    string `json:"state_dir"`
	Hostname    string `json:"hostname"`
	Host        string `json:"host"`
	User        string `json:"user"`
	Password    string `json:"password"`
	Domain      string `json:"domain"`
	Remote      bool   `json:"remote"`
	Share       string `json:"share"`
	Path        string `json:"path"`
	From        string `json:"from"`
	To          string `json:"to"`
	Destination string `json:"destination"`
	Source      string `json:"source"`
	RemotePath  string `json:"remote_path"`
	Body        string `json:"body"`
	BatchID     string `json:"id"`
}

func parseResult(value string) any {
	var result any
	if json.Unmarshal([]byte(value), &result) == nil {
		return result
	}
	return value
}

func dispatch(r request) (any, error) {
	var p params
	if len(r.Params) != 0 && string(r.Params) != "null" {
		if err := json.Unmarshal(r.Params, &p); err != nil {
			return nil, errors.New("Tham số yêu cầu phải là một đối tượng JSON")
		}
	}
	switch r.Method {
	case "start":
		if p.StateDir == "" {
			return nil, errors.New("Thiếu thư mục dữ liệu Tailscale")
		}
		if p.Hostname == "" {
			return nil, nasnet.StartDesktop(p.StateDir)
		}
		return nil, nasnet.StartDesktopWithHostname(p.StateDir, p.Hostname)
	case "state":
		return parseResult(nasnet.State()), nil
	case "login":
		url, err := nasnet.LoginURL()
		return map[string]string{"url": url}, err
	case "logout":
		return nil, nasnet.Logout()
	case "discover":
		value, err := nasnet.Discover()
		return parseResult(value), err
	case "connect":
		value, err := nasnet.Connect(p.Host, p.User, p.Password, p.Domain, p.Remote)
		return parseResult(value), err
	case "mount":
		value, err := nasnet.Mount(p.Share)
		return parseResult(value), err
	case "list":
		value, err := nasnet.List(p.Path)
		return parseResult(value), err
	case "media_info":
		value, err := nasnet.Stat(p.Path)
		return parseResult(value), err
	case "mkdir":
		return nil, nasnet.Mkdir(p.Path)
	case "rename":
		return nil, nasnet.Rename(p.From, p.To)
	case "remove":
		return nil, nasnet.Remove(p.Path)
	case "download":
		destination := p.Destination
		if destination == "" {
			destination = p.To
		}
		return nil, nasnet.Download(p.RemotePath, destination)
	case "upload":
		return nil, nasnet.Upload(p.Source, p.RemotePath)
	case "media":
		url, err := nasnet.MediaURL(p.RemotePath)
		return map[string]string{"url": url}, err
	case "stop_media":
		nasnet.StopMedia()
		return nil, nil
	case "transfer":
		return parseResult(nasnet.TransferState()), nil
	case "cancel":
		nasnet.CancelTransfer()
		nasnet.CancelConnection()
		return nil, nil
	case "batch_begin":
		id, err := nasnet.BeginTransferBatch()
		return map[string]string{"id": id}, err
	case "batch_end":
		nasnet.EndTransferBatch(p.BatchID)
		return nil, nil
	case "disconnect":
		nasnet.Disconnect()
		return nil, nil
	case "router_request":
		value, err := nasnet.RouterRequest(p.Host, p.Body, p.Remote)
		if err != nil {
			return nil, err
		}
		var decoded any
		if json.Unmarshal([]byte(value), &decoded) == nil {
			return decoded, nil
		}
		return map[string]string{"body": value}, nil
	case "stop":
		return nil, nasnet.StopDesktop()
	default:
		return nil, fmt.Errorf("Chức năng My Nas không được hỗ trợ: %s", strings.TrimSpace(r.Method))
	}
}

func writeResponse(w io.Writer, mu *sync.Mutex, v response) error {
	data, err := json.Marshal(v)
	if err != nil {
		data = []byte(`{"id":0,"error":"response encoding failed"}`)
	}
	mu.Lock()
	defer mu.Unlock()
	_, err = w.Write(append(data, '\n'))
	return err
}

func handle(line []byte) response { return handleWith(line, dispatch) }

func handleWith(line []byte, call func(request) (any, error)) (result response) {
	defer func() {
		if recover() != nil {
			result = response{ID: requestID(line), Error: "Thao tác gặp lỗi nội bộ. Hãy thử kết nối lại."}
		}
	}()
	var req request
	if err := json.Unmarshal(line, &req); err != nil {
		return response{Error: "Yêu cầu JSON không hợp lệ"}
	}
	if req.ID <= 0 || req.Method == "" {
		return response{ID: req.ID, Error: "Thiếu mã yêu cầu hoặc tên chức năng"}
	}
	value, err := call(req)
	if err != nil {
		return response{ID: req.ID, Error: err.Error()}
	}
	return response{ID: req.ID, Result: value}
}

func run(in io.Reader, out io.Writer) error {
	return runWith(in, out, dispatch, func() {
		nasnet.CancelTransfer()
		nasnet.CancelConnection()
	}, func() { _ = nasnet.StopDesktop() })
}

type lineResult struct {
	line []byte
	err  error
}

func runWith(in io.Reader, out io.Writer, call func(request) (any, error), cancel, shutdown func()) error {
	log.SetOutput(io.Discard)
	lines := make(chan lineResult)
	go func() {
		defer close(lines)
		scanner := bufio.NewScanner(in)
		scanner.Buffer(make([]byte, 64*1024), maxLine)
		for scanner.Scan() {
			lines <- lineResult{line: append([]byte(nil), scanner.Bytes()...)}
		}
		lines <- lineResult{err: scanner.Err()}
	}()
	gate := make(chan struct{}, maxInFlight)
	controlGate := make(chan struct{}, 2)
	var wg sync.WaitGroup
	var writeMu sync.Mutex
	writeFailure := make(chan struct{}, 1)
	write := func(r response) {
		if err := writeResponse(out, &writeMu, r); err != nil {
			select {
			case writeFailure <- struct{}{}:
			default:
			}
			cancel()
		}
	}
	reading := true
	var scanErr error
	for reading {
		select {
		case <-writeFailure:
			if closer, ok := in.(io.Closer); ok {
				_ = closer.Close()
			}
			reading = false
		case item, ok := <-lines:
			if !ok {
				reading = false
				continue
			}
			if item.err != nil {
				scanErr = item.err
				reading = false
				continue
			}
			line := item.line
			if len(bytes.TrimSpace(line)) == 0 {
				continue
			}
			isControl := false
			var header struct {
				Method string `json:"method"`
			}
			_ = json.Unmarshal(line, &header)
			if header.Method == "cancel" {
				write(handleWith(line, call))
				continue
			}
			switch header.Method {
			case "transfer", "state", "stop_media", "batch_end":
				isControl = true
				select {
				case controlGate <- struct{}{}:
				default:
					write(response{ID: requestID(line), Error: "My Nas đang bận. Vui lòng thử lại sau."})
					continue
				}
			default:
				select {
				case gate <- struct{}{}:
				default:
					write(response{ID: requestID(line), Error: "My Nas đang bận. Vui lòng thử lại sau."})
					continue
				}
			}
			wg.Add(1)
			go func() {
				defer wg.Done()
				if isControl {
					defer func() { <-controlGate }()
				} else {
					defer func() { <-gate }()
				}
				write(handleWith(line, call))
			}()
		}
	}
	cancel()
	wg.Wait()
	shutdown()
	return scanErr
}

func requestID(line []byte) int64 {
	var header struct {
		ID int64 `json:"id"`
	}
	_ = json.Unmarshal(line, &header)
	return header.ID
}

func main() {
	if err := run(os.Stdin, os.Stdout); err != nil {
		// Never write diagnostics to stdout, which is the protocol channel.
		fmt.Fprintln(os.Stderr, "My Nas network helper input error:", err)
		os.Exit(2)
	}
}
