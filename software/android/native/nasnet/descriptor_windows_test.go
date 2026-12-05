//go:build windows

package nasnet

import (
	"os"
	"syscall"
)

func duplicateTestDescriptor(file *os.File) (uintptr, error) {
	process, err := syscall.GetCurrentProcess()
	if err != nil {
		return 0, err
	}
	var duplicate syscall.Handle
	err = syscall.DuplicateHandle(process, syscall.Handle(file.Fd()), process, &duplicate, 0, false, syscall.DUPLICATE_SAME_ACCESS)
	return uintptr(duplicate), err
}
