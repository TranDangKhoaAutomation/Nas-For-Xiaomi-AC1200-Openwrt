package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestHandleRejectsUnknownMethodWithoutDispatch(t *testing.T) {
	r := handle([]byte(`{"id":7,"method":"run","params":{"command":"whoami"}}`))
	if r.ID != 7 || !strings.Contains(r.Error, "không được hỗ trợ") {
		t.Fatalf("unexpected response: %#v", r)
	}
}

func TestHandleValidatesParamsShape(t *testing.T) {
	r := handle([]byte(`{"id":8,"method":"state","params":[]}`))
	if r.ID != 8 || r.Error != "Tham số yêu cầu phải là một đối tượng JSON" {
		t.Fatalf("unexpected response: %#v", r)
	}
}

func TestHandleRequiresPositiveIDAndMethod(t *testing.T) {
	for _, input := range []string{`{"id":0,"method":"state"}`, `{"id":1}`} {
		r := handle([]byte(input))
		if r.Error == "" {
			t.Fatalf("expected validation error for %s", input)
		}
	}
}

func TestHandleContainsUnexpectedPanic(t *testing.T) {
	r := handleWith([]byte(`{"id":5,"method":"panic"}`), func(request) (any, error) { panic("sensitive internal detail") })
	if r.ID != 5 || r.Error != "Thao tác gặp lỗi nội bộ. Hãy thử kết nối lại." || strings.Contains(r.Error, "sensitive") {
		t.Fatalf("unexpected panic response: %#v", r)
	}
}

func TestRunEOFCancelsWorkBeforeWaiting(t *testing.T) {
	reader, writer := io.Pipe()
	released := make(chan struct{})
	started := make(chan struct{}, 1)
	var releaseOnce sync.Once
	cancel := func() { releaseOnce.Do(func() { close(released) }) }
	dispatcher := func(request) (any, error) {
		started <- struct{}{}
		<-released
		return nil, nil
	}
	done := make(chan error, 1)
	go func() { done <- runWith(reader, io.Discard, dispatcher, cancel, func() {}) }()
	_, _ = io.WriteString(writer, `{"id":1,"method":"long"}`+"\n")
	select {
	case <-started:
	case <-time.After(time.Second):
		t.Fatal("request was not dispatched")
	}
	_ = writer.Close()
	select {
	case err := <-done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(time.Second):
		t.Fatal("run waited for in-flight work before invoking cancellation")
	}
}

func TestRunBusyGateStillReadsCancel(t *testing.T) {
	reader, writer := io.Pipe()
	started := make(chan struct{}, maxInFlight)
	released := make(chan struct{})
	var releaseOnce sync.Once
	var canceled atomic.Bool
	dispatcher := func(req request) (any, error) {
		if req.Method == "cancel" {
			canceled.Store(true)
			return nil, nil
		}
		started <- struct{}{}
		<-released
		return nil, nil
	}
	done := make(chan error, 1)
	var output bytes.Buffer
	go func() {
		done <- runWith(reader, &output, dispatcher, func() { releaseOnce.Do(func() { close(released) }) }, func() {})
	}()
	for i := 1; i <= maxInFlight; i++ {
		_, _ = io.WriteString(writer, `{"id":`+fmt.Sprint(i)+`,"method":"long"}`+"\n")
	}
	for i := 0; i < maxInFlight; i++ {
		<-started
	}
	_, _ = io.WriteString(writer, `{"id":99,"method":"queued"}`+"\n"+`{"id":100,"method":"cancel"}`+"\n")
	deadline := time.After(time.Second)
	for !canceled.Load() {
		select {
		case <-deadline:
			t.Fatal("cancel was blocked by saturated work admission")
		default:
			time.Sleep(time.Millisecond)
		}
	}
	_ = writer.Close()
	if err := <-done; err != nil {
		t.Fatal(err)
	}
	if got := countResponses(&output); got != maxInFlight+2 {
		t.Fatalf("got %d responses", got)
	}
}

func TestSaturatedControlGateDoesNotBlockCancel(t *testing.T) {
	reader, writer := io.Pipe()
	started := make(chan struct{}, 2)
	released := make(chan struct{})
	var releaseOnce sync.Once
	var canceled atomic.Bool
	dispatcher := func(req request) (any, error) {
		if req.Method == "cancel" {
			canceled.Store(true)
			return nil, nil
		}
		started <- struct{}{}
		<-released
		return nil, nil
	}
	var output bytes.Buffer
	done := make(chan error, 1)
	go func() {
		done <- runWith(reader, &output, dispatcher, func() { releaseOnce.Do(func() { close(released) }) }, func() {})
	}()
	_, _ = io.WriteString(writer, `{"id":1,"method":"state"}`+"\n"+`{"id":2,"method":"transfer"}`+"\n")
	for i := 0; i < 2; i++ {
		<-started
	}
	_, _ = io.WriteString(writer, `{"id":3,"method":"state"}`+"\n"+`{"id":4,"method":"cancel"}`+"\n")
	deadline := time.After(time.Second)
	for !canceled.Load() {
		select {
		case <-deadline:
			t.Fatal("cancel blocked behind a full control gate")
		default:
			time.Sleep(time.Millisecond)
		}
	}
	_ = writer.Close()
	if err := <-done; err != nil {
		t.Fatal(err)
	}
	if got := countResponses(&output); got != 4 {
		t.Fatalf("got %d responses", got)
	}
}

func TestWriteErrorCancelsOwnedWork(t *testing.T) {
	reader, writer := io.Pipe()
	outReader, outWriter := io.Pipe()
	_ = outReader.Close()
	canceled := make(chan struct{}, 1)
	done := make(chan error, 1)
	go func() {
		done <- runWith(reader, outWriter, func(request) (any, error) { return "ok", nil }, func() { canceled <- struct{}{} }, func() {})
	}()
	_, _ = io.WriteString(writer, `{"id":1,"method":"state"}`+"\n")
	_ = writer.Close()
	select {
	case <-canceled:
	case <-time.After(time.Second):
		t.Fatal("broken output did not cancel owned work")
	}
	select {
	case err := <-done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(time.Second):
		t.Fatal("run did not stop after output failure")
	}
	_ = outWriter.Close()
}

func countResponses(output *bytes.Buffer) int {
	count := 0
	scanner := bufio.NewScanner(strings.NewReader(output.String()))
	for scanner.Scan() {
		var r response
		if err := json.Unmarshal(scanner.Bytes(), &r); err != nil {
			return -1
		}
		count++
	}
	return count
}
