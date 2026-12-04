package nasnet

import (
	"errors"
	"strings"
	"sync"
)

type pathActivity struct {
	scope  string
	paths  []string
	backup bool
}

var pathActivityMu sync.Mutex
var pathActivities = map[*pathActivity]struct{}{}

func fileScope(host, share string) string {
	return strings.ToLower(strings.TrimSpace(host) + "\n" + share)
}
func normalizedActivityPath(p string) string {
	return strings.ToLower(strings.ReplaceAll(p, "/", "\\"))
}
func pathContains(parent, child string) bool {
	parent, child = normalizedActivityPath(parent), normalizedActivityPath(child)
	return parent == child || strings.HasPrefix(child, parent+"\\")
}
func overlappingPaths(a, b string) bool { return pathContains(a, b) || pathContains(b, a) }

// Deletion and backup writes acquire opposing path leases atomically. This
// prevents deleting a live partial upload, without blocking unrelated backups.
func beginPathActivity(scope string, backup bool, paths ...string) (func(), error) {
	pathActivityMu.Lock()
	defer pathActivityMu.Unlock()
	for active := range pathActivities {
		if active.scope != scope || active.backup == backup {
			continue
		}
		for _, a := range active.paths {
			for _, b := range paths {
				if a != "" && b != "" && overlappingPaths(a, b) {
					if backup {
						return nil, errors.New("Thư mục sao lưu đang được đổi tên hoặc xóa; sẽ thử lại sau")
					}
					return nil, errors.New("Mục này đang nhận dữ liệu sao lưu. Dừng sao lưu hoặc chờ gửi xong rồi thử xóa lại")
				}
			}
		}
	}
	activity := &pathActivity{scope: scope, paths: paths, backup: backup}
	pathActivities[activity] = struct{}{}
	return func() { pathActivityMu.Lock(); delete(pathActivities, activity); pathActivityMu.Unlock() }, nil
}
