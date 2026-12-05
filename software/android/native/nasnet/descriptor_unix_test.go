//go:build !windows

package nasnet

import (
	"os"
	"syscall"
)

func duplicateTestDescriptor(file *os.File) (uintptr, error) {
	fd, err := syscall.Dup(int(file.Fd()))
	return uintptr(fd), err
}
