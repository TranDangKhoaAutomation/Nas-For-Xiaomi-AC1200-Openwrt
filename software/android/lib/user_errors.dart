import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';

enum UserOperation {
  general,
  connect,
  network,
  list,
  createFolder,
  rename,
  delete,
  trash,
  restore,
  purge,
  upload,
  download,
  edit,
  backup,
  router,
  preview,
  playback,
  subtitle,
}

/// Only app-authored text belongs here. Never wrap a server/exception message.
class UserMessage implements Exception {
  const UserMessage(this.message);
  final String message;
}

String _failureTitle(UserOperation operation) => switch (operation) {
  UserOperation.connect => 'Chưa kết nối được NAS.',
  UserOperation.network => 'Chưa kết nối được Tailscale.',
  UserOperation.list => 'Chưa mở được thư mục.',
  UserOperation.createFolder => 'Chưa tạo được thư mục.',
  UserOperation.rename => 'Chưa đổi được tên.',
  UserOperation.delete => 'Chưa xóa xong mục đã chọn.',
  UserOperation.trash => 'Chưa chuyển được mục vào thùng rác.',
  UserOperation.restore => 'Chưa khôi phục được mục.',
  UserOperation.purge => 'Chưa xóa vĩnh viễn được mục.',
  UserOperation.upload => 'Chưa tải tệp lên NAS.',
  UserOperation.download => 'Chưa lưu được tệp về điện thoại.',
  UserOperation.edit => 'Chưa lưu được ảnh đã chỉnh sửa.',
  UserOperation.backup => 'Sao lưu chưa hoàn tất.',
  UserOperation.router => 'Chưa thực hiện được thao tác trên router.',
  UserOperation.preview => 'Chưa xem được tệp.',
  UserOperation.playback => 'Chưa phát được tệp.',
  UserOperation.subtitle => 'Chưa mở được phụ đề.',
  UserOperation.general => 'Chưa hoàn tất thao tác.',
};

/// External errors are classified, never displayed verbatim. The fallback must
/// also be safe for new server errors, file paths, credentials and stack traces.
String readableError(
  Object error, {
  UserOperation operation = UserOperation.general,
  bool includeAction = true,
}) {
  if (error is UserMessage) return error.message;
  if (error is PlatformException && error.details is Map) {
    final details = error.details as Map;
    if (details['kind'] == 'batchDownload' &&
        details['saved'] is int &&
        details['total'] is int) {
      final total = details['total'] as int;
      final saved = details['saved'] as int;
      if (total > 0 && saved >= 0 && saved <= total) {
        final reason = readableError(
          PlatformException(code: error.code, message: error.message),
          operation: UserOperation.download,
        );
        return 'Đã lưu $saved trong $total tệp. Các tệp còn lại chưa tải xong. $reason';
      }
    }
  }
  final raw = error is PlatformException
      ? error.message ?? ''
      : error.toString();
  final text = _errorReason(raw);
  bool has(List<String> values) => values.any(text.contains);
  String explain(String reason) =>
      '${includeAction ? '${_failureTitle(operation)} ' : ''}$reason'
      '${operation == UserOperation.upload && raw.contains('tệp có thể còn một phần') ? ' Tệp tải lên có thể chưa đầy đủ; giữ tệp gốc và kiểm tra trên NAS trước khi tải lại.' : ''}';

  if (error is PlatformException && error.code == 'ROUTER') {
    const diskErrors = <String, String>{
      'busy':
          'Router đang xử lý ổ đĩa. Chờ thao tác hiện tại xong rồi thử lại.',
      'volume_missing': 'Không tìm thấy phân vùng đã chọn. Kiểm tra ổ USB còn kết nối rồi làm mới danh sách ổ đĩa.',
      'password_required': 'Cần mật khẩu BitLocker để mở khóa ổ này. Đây không phải mật khẩu SMB hoặc mật khẩu router.',
      'invalid_password':
          'Mật khẩu BitLocker nhập vào không hợp lệ. Nhập lại mật khẩu mở ổ.',
      'unlock_failed': 'Chưa mở khóa được BitLocker. Kiểm tra mật khẩu mở ổ; nếu vẫn lỗi, kiểm tra trạng thái ổ trên router.',
      'unmount_failed': 'Chưa tháo gắn được ổ. Đóng tệp, video và tác vụ sao lưu đang dùng ổ rồi thử lại; chưa rút cáp USB.',
      'mount_failed': 'Chưa gắn được ổ đĩa. Kiểm tra trạng thái hệ thống tệp, cáp và nguồn USB trong giao diện router.',
      'driver_missing': 'Router thiếu trình điều khiển hệ thống tệp của ổ. Cập nhật gói hỗ trợ ổ đĩa trên router rồi thử lại.',
      'module_missing': 'Router thiếu thành phần hỗ trợ mở BitLocker. Cập nhật bộ cài NAS cho router rồi thử lại.',
      'not_configured': 'Phân vùng chưa được thiết lập. Mở Hệ thống → Ổ đĩa trên router để lưu thiết lập trước.',
      'state_unavailable': 'Router chưa tạo được trạng thái xử lý. Kiểm tra dung lượng trống và dịch vụ NAS trên router rồi thử lại.',
      'save_failed': 'Chưa lưu được thiết lập trên router. Kiểm tra dung lượng trống và quyền quản trị rồi thử lại.',
      'path_in_use': 'Đường dẫn gắn đã được dùng cho ổ khác. Chọn đường dẫn khác trong Hệ thống → Ổ đĩa trên router.',
      'mounted_path': 'Ổ đang được gắn tại đường dẫn khác. Tháo gắn an toàn trước khi sửa đường dẫn.',
      'invalid_path': 'Đường dẫn gắn ổ không hợp lệ. Sửa lại trong Hệ thống → Ổ đĩa trên router.',
      'invalid_name': 'Tên phân vùng không hợp lệ. Sửa lại tên trong Hệ thống → Ổ đĩa trên router.',
      'invalid_action':
          'Router chưa hỗ trợ thao tác này. Làm mới danh sách ổ và thử lại.',
    };
    final reason = diskErrors[text.trim()];
    if (reason != null) return explain(reason);
  }

  if (has([
    'đã hủy',
    'context canceled',
    'cancelled',
    'canceled',
    'phiên sao lưu đã dừng',
  ])) {
    if (text.contains('đã hủy kết nối nas')) return 'Đã hủy kết nối NAS.';
    return 'Đã dừng thao tác theo yêu cầu của bạn.';
  }
  if (has([
    'share access flags are incompatible',
    'sharing violation',
    'status_sharing_violation',
    'being used by another process',
    'file is in use',
    'resource busy',
    'device or resource busy',
    'device is currently busy',
    'delete pending',
  ])) {
    return explain(
      'Tệp hoặc thư mục đang được sử dụng. Đóng phần xem trước và các ứng dụng đang mở tệp trên thiết bị khác, chờ một lát rồi thử lại.',
    );
  }
  if (has([
    'logon failure',
    'logon_failure',
    'authentication failed',
    'không đăng nhập được smb',
    'wrong password',
    'sai mật khẩu',
    'attempted logon is invalid',
  ])) {
    return explain(
      'Chưa đăng nhập được tài khoản chia sẻ tệp (SMB). Kiểm tra tên tài khoản và mật khẩu SMB trong trang Tài khoản trên router.',
    );
  }
  if (has([
    'account disabled',
    'account locked',
    'account restriction',
    'password expired',
    'password has expired',
    'account is currently disabled',
    'account has been automatically locked',
  ])) {
    return explain(
      'Tài khoản chia sẻ tệp đang bị khóa, vô hiệu hóa hoặc hết hạn mật khẩu. Kiểm tra tài khoản trên router.',
    );
  }
  if (has([
    'read-only',
    'read only',
    'write protected',
    'write-protected',
    'media_write_protected',
    'chỉ đọc',
  ])) {
    return explain(
      'Ổ đĩa đang ở chế độ chỉ đọc. Bạn vẫn có thể xem hoặc tải tệp về. Mở mục Ổ đĩa để kiểm tra nguyên nhân trước khi bật ghi.',
    );
  }
  if (has([
    'no space left',
    'disk full',
    'disk_full',
    'quota exceeded',
    'enospc',
    'disk was full',
    'không đủ dung lượng',
  ])) {
    return explain(
      operation == UserOperation.download
          ? 'Bộ nhớ đích có thể đã đầy hoặc hết hạn mức. Kiểm tra dung lượng nơi lưu đã chọn, dọn chỗ trống rồi thử lại.'
          : 'Nơi lưu có thể đã đầy hoặc hết hạn mức. Kiểm tra dung lượng thư mục đích và ổ NAS, dọn chỗ trống rồi thử lại.',
    );
  }
  if (has([
    'securityexception',
    'mất quyền đọc',
    'cấp quyền đọc',
    'quyền truy cập ảnh',
    'cho phép truy cập ảnh',
    'cho phép truy cập video',
    'cấp quyền ảnh',
    'cấp quyền video',
  ])) {
    return explain(
      'Ứng dụng chưa có quyền đọc dữ liệu trên điện thoại. Vào Cài đặt Android → Ứng dụng → My Nas → Quyền, cấp quyền ảnh/video hoặc chọn lại thư mục nguồn trong Sao lưu.',
    );
  }
  if (has([
    'access denied',
    'access_denied',
    'permission denied',
    'operation not permitted',
  ])) {
    return explain(
      operation == UserOperation.download
          ? 'Chưa có quyền truy cập tệp hoặc nơi lưu. Kiểm tra quyền tài khoản SMB và chọn thư mục lưu mà điện thoại cho phép ghi.'
          : 'Tài khoản SMB chưa có quyền thực hiện thao tác này. Kiểm tra quyền của tài khoản trong trang Tài khoản và Chia sẻ mạng trên router.',
    );
  }
  if ((text.contains('directory') && text.contains('not empty')) ||
      has([
        'directory is not empty',
        'directory not empty',
        'directory_not_empty',
      ])) {
    return explain(
      'Thư mục vẫn còn dữ liệu. Chọn Xóa và xác nhận xóa cả nội dung bên trong nếu bạn muốn xóa thư mục này.',
    );
  }
  if (has([
    'bad_network_name',
    'bad network name',
    'router chưa có thư mục chia sẻ smb',
    'specified share name cannot be found',
  ])) {
    return explain(
      'Chưa tìm thấy thư mục chia sẻ. Mở Chia sẻ mạng trên router để kiểm tra tên chia sẻ và ổ đĩa đã được gắn.',
    );
  }
  if (has([
    'no such file',
    'not found',
    'object_name_not_found',
    'object_path_not_found',
    'cannot find the file',
    'does not exist',
  ])) {
    return explain(
      'Tệp hoặc thư mục không còn ở vị trí này. Nhấn Làm mới rồi chọn lại mục cần dùng.',
    );
  }
  if (has([
    'already exists',
    'file exists',
    'object_name_collision',
    'đã tồn tại với kích thước khác',
    'đã có mục cùng tên ở vị trí cũ',
  ])) {
    return explain(
      operation == UserOperation.restore
          ? 'Vị trí cũ đã có mục trùng tên. Cả hai bản được giữ nguyên; đổi tên mục hiện tại rồi khôi phục lại.'
          : 'Đã có tệp hoặc thư mục trùng tên ở nơi lưu. Dữ liệu cũ được giữ nguyên; hãy đổi tên hoặc chọn thư mục khác.',
    );
  }
  if (has(['corrupt disk', 'corrupt file', 'disk_corrupt', 'file_corrupt'])) {
    return explain(
      'Hệ thống tệp báo dữ liệu bị lỗi. Tạm dừng ghi và kiểm tra ổ đĩa; không format hoặc xóa dữ liệu để xử lý lỗi này.',
    );
  }
  if (has([
    'input/output error',
    'i/o error',
    'data error',
    'device not ready',
    'lỗi i/o',
  ])) {
    return explain(
      'Ổ đĩa báo lỗi đọc/ghi. Tạm dừng ghi dữ liệu và kiểm tra trạng thái ổ, cáp USB cùng nguồn cấp trên router.',
    );
  }
  if (has([
    'signing required',
    'unverified packet',
    'message signature verification',
    'signature verification failed',
  ])) {
    return explain(
      'Không xác minh được chữ ký phản hồi từ NAS. Cập nhật My Nas hoặc kiểm tra dịch vụ SMB trên NAS.',
    );
  }
  if (has(['35 giây'])) {
    return explain(
      'NAS chưa phản hồi sau 35 giây. Kiểm tra router đang bật, địa chỉ IP và kết nối Tailscale rồi kết nối lại.',
    );
  }
  if (isTransientNasFailure(error) ||
      has([
        'timeoutexception',
        'timed out',
        'timeout',
        'deadline exceeded',
        'connection reset',
        'connection closed',
        'network is unreachable',
        'no route to host',
        'socketexception',
        'host is down',
        'connection refused',
        'failed host lookup',
      ])) {
    return explain(
      'Kết nối tới NAS bị gián đoạn hoặc hết thời gian chờ. Kiểm tra mạng và router; nếu dùng từ xa, kiểm tra Tailscale rồi kết nối lại.',
    );
  }
  if (has([
    'chưa kết nối nas',
    'chưa kết nối smb',
    'chưa chọn thư mục chia sẻ',
  ])) {
    return explain(
      'Vào mục Kết nối để kết nối NAS và chọn thư mục chia sẻ trước.',
    );
  }
  if (has([
    'đăng nhập tailscale',
    'tailscale trong ứng dụng chưa',
    'bật kết nối từ xa',
  ])) {
    return explain(
      'Vào Kết nối → Tailscale và đăng nhập trong My Nas, sau đó thử lại.',
    );
  }
  if (has([
    'router chưa có đường kết nối',
    'chưa lấy được trang đăng nhập tailscale',
  ])) {
    return explain(
      'Kiểm tra Internet và router có trực tuyến trong cùng mạng Tailscale được cấp quyền, sau đó thử lại.',
    );
  }
  if (has(['pdf vượt quá', 'giới hạn 32 mib'])) {
    return explain(
      'Trình xem PDF hỗ trợ tối đa 32 MiB. Tải tệp về và mở bằng ứng dụng đọc PDF trên điện thoại.',
    );
  }
  if (has(['mynas_preview_too_large'])) {
    return explain(
      'Tệp vượt giới hạn 32 MiB của trình xem tài liệu. Tải tệp về để mở bằng ứng dụng khác.',
    );
  }
  if (has(['mynas_preview_locked'])) {
    return explain(
      'Tài liệu có mật khẩu hoặc được mã hóa. Tải tệp về để mở bằng ứng dụng hỗ trợ nhập mật khẩu.',
    );
  }
  if (has(['mynas_preview_complex'])) {
    return explain(
      'Tài liệu vượt giới hạn xử lý của trình xem. Tải tệp về để mở bằng ứng dụng khác.',
    );
  }
  if (has(['mynas_preview_unavailable'])) {
    return explain(
      'Chưa đọc được dữ liệu từ NAS. Kiểm tra kết nối, làm mới thư mục rồi mở lại tệp.',
    );
  }
  if (has(['mynas_preview_format'])) {
    return explain(
      'Trình xem chưa đọc được cấu trúc tài liệu này. Tải tệp về để kiểm tra bằng ứng dụng phù hợp.',
    );
  }
  if (has(['pdf có quá nhiều trang'])) {
    return explain(
      'PDF vượt giới hạn 2.000 trang của trình xem. Tải tệp về để mở bằng ứng dụng đọc PDF khác.',
    );
  }
  if (has(['encrypted', 'password-protected', 'password protected'])) {
    return explain(
      'Tài liệu có mật khẩu hoặc được mã hóa. Tải tệp về để mở bằng ứng dụng hỗ trợ nhập mật khẩu.',
    );
  }
  if (has([
    'unsupported',
    'not supported',
    'định dạng tài liệu chưa hỗ trợ',
    'decoder',
    'codec',
    'tệp không phải văn bản',
  ])) {
    return explain(
      'Trình xem chưa hỗ trợ định dạng này. Tải tệp về rồi mở bằng ứng dụng phù hợp trên điện thoại.',
    );
  }

  // Native validation messages are matched explicitly; even a Vietnamese server
  // error may contain paths or diagnostic text and must not bypass the boundary.
  const validation = <String, String>{
    'mục này đang nhận dữ liệu sao lưu': 'Mục này đang nhận ảnh/video sao lưu. Vào Sao lưu → Dừng, hoặc chờ gửi xong rồi thử xóa lại.',
    'thư mục sao lưu đang được đổi tên hoặc xóa': 'Thư mục đích đang được đổi tên hoặc xóa. Sao lưu sẽ thử lại sau khi thao tác hoàn tất.',
    'chưa đóng được phiên xem trước': 'Chưa giải phóng được tệp đang xem trước. Ngắt rồi kết nối lại NAS trước khi thử xóa lại.',
    'nhập địa chỉ router, tài khoản và mật khẩu smb':
        'Điền địa chỉ router, tài khoản và mật khẩu SMB trong mục Kết nối.',
    'nhập địa chỉ ipv4': 'Nhập địa chỉ IP của router trong mạng nhà hoặc địa chỉ Tailscale, ví dụ 192.168.1.1. Không nhập đường dẫn trang web.',
    'chỉ dùng địa chỉ lan': 'Dùng địa chỉ IP trong mạng nhà hoặc Tailscale của router, không dùng địa chỉ Internet công cộng.',
    'nhập ip lan': 'Nhập địa chỉ IP mạng nhà hoặc Tailscale của NAS trong thiết lập sao lưu.',
    'nhập tài khoản smb': 'Nhập tên tài khoản chia sẻ tệp (SMB), không phải tài khoản quản trị router.',
    'nhập mật khẩu smb':
        'Nhập mật khẩu của tài khoản SMB trong thiết lập sao lưu rồi nhấn Lưu.',
    'nhập tên chia sẻ smb': 'Điền tên thư mục chia sẻ trong thiết lập sao lưu, ví dụ DANGKHOA; không nhập cả đường dẫn.',
    'thiếu tài khoản hoặc thư mục chia sẻ':
        'Điền tài khoản và thư mục chia sẻ NAS trong thiết lập sao lưu.',
    'dừng sao lưu trước': 'Sao lưu đang chạy. Nhấn Dừng trong mục Sao lưu, sau đó sửa và lưu thiết lập.',
    'lưu thiết lập trước': 'Điền nguồn và nơi lưu trong mục Sao lưu, nhấn Lưu rồi mới bắt đầu sao lưu.',
    'chọn từ 1 đến 16':
        'Chọn từ 1 đến 16 thư mục nguồn, hoặc chọn Toàn bộ ảnh và video.',
    'chọn ảnh hoặc video':
        'Bật ít nhất một loại dữ liệu: Ảnh hoặc Video trong mục Sao lưu.',
    'nguồn sao lưu không hợp lệ':
        'Chọn lại nguồn ảnh/video trong mục Sao lưu rồi nhấn Lưu.',
    'lịch sao lưu không hợp lệ':
        'Chọn lại chu kỳ sao lưu trong mục Sao lưu rồi nhấn Lưu.',
    'thư mục nguồn không hỗ trợ đọc tiếp':
        'Chọn thư mục trong bộ nhớ điện thoại làm nguồn sao lưu rồi thử lại.',
    'ảnh nguồn đang được sửa':
        'Ảnh đang được chỉnh sửa. Lưu xong ảnh rồi sao lưu lại.',
    'ảnh nguồn đã thay đổi': 'Ảnh đã thay đổi trong khi sao lưu. Sao lưu lại để gửi phiên bản mới nhất.',
    'tệp tạm lớn hơn nguồn': 'Bản sao lưu dở dang không khớp ảnh gốc. Chọn thư mục đích mới rồi sao lưu lại; giữ dữ liệu cũ để kiểm tra.',
    'không mở được ảnh/video nguồn': 'Không đọc được ảnh/video nguồn trên điện thoại. Kiểm tra tệp còn tồn tại và quyền đọc dữ liệu.',
    'tên thư mục chia sẻ không hợp lệ': 'Tên chia sẻ không hợp lệ. Chọn lại một thư mục trong danh sách chia sẻ NAS.',
    'không thao tác trên gốc': 'Không thể xóa hoặc đổi tên thư mục chia sẻ gốc. Hãy chọn một mục bên trong.',
    'đường dẫn vượt ngoài': 'Đường dẫn nằm ngoài thư mục chia sẻ. Quay về thư mục gốc rồi chọn lại.',
    'đường dẫn không hợp lệ':
        'Đường dẫn không hợp lệ. Làm mới thư mục rồi chọn lại tệp.',
    'thông tin khôi phục không hợp lệ': 'Mục này có thông tin khôi phục bị lỗi. Dữ liệu vẫn được giữ trong Thùng rác; chưa tự xóa.',
    'chưa đọc được thông tin khôi phục': 'Chưa đọc được thông tin khôi phục của mục này. Làm mới Thùng rác rồi thử lại; dữ liệu vẫn được giữ.',
    'thông tin thùng rác quá lớn': 'Thông tin khôi phục của mục này bị lỗi hoặc vượt giới hạn. Dữ liệu vẫn được giữ trên NAS.',
    'mục thùng rác không hợp lệ': 'Mục thùng rác không còn hoặc không đủ thông tin. Làm mới Thùng rác trước khi thử lại.',
    'mục này đã bắt đầu xóa vĩnh viễn': 'Mục đã bắt đầu xóa vĩnh viễn và có thể chỉ còn một phần dữ liệu. Tiếp tục xóa hoặc xem Thông tin mục để kiểm tra phần còn lại trên NAS.',
    'thư mục .mynas-trash đã có dữ liệu khác': 'Thư mục dành cho Thùng rác đã có dữ liệu chưa nhận diện. Dữ liệu được giữ nguyên; kiểm tra thư mục trên NAS trước khi dùng.',
    'thư mục thùng rác chưa có định dạng': 'Chưa nhận diện được thông tin Thùng rác trên NAS. Dữ liệu được giữ nguyên; kiểm tra thư mục trên NAS.',
    'dùng trang thùng rác':
        'Mở Thêm → Thùng rác để khôi phục hoặc xóa vĩnh viễn mục này.',
    'vị trí thùng rác không hợp lệ':
        'Chưa tải được trang Thùng rác này. Nhấn Làm mới rồi thử lại.',
    'đích sao lưu': 'Thư mục đích sao lưu không hợp lệ. Chọn lại nơi lưu trong mục Sao lưu.',
    'thư mục đích không hợp lệ': 'Tên thư mục sao lưu không hợp lệ. Không dùng dấu .. hoặc ký tự đặc biệt; sửa lại trong mục Sao lưu.',
    'tên tệp không hợp lệ': 'Tên tệp không hợp lệ. Dùng tên khác, không có dấu /, \\ hoặc ký tự điều khiển.',
    'hãy mở thư mục để chọn':
        'Mở thư mục rồi chọn các tệp bên trong để tải về.',
    'chưa có trình chọn thư mục': 'Điện thoại chưa mở được trình chọn thư mục. Bật ứng dụng Tệp của Android rồi thử lại.',
    'chưa chọn được nơi lưu': 'Chọn một thư mục mà điện thoại cho phép ghi, ví dụ thư mục con trong Downloads.',
    'chưa mở được tệp đích': 'Không ghi được vào nơi lưu đã chọn. Chọn một thư mục khác và kiểm tra dung lượng trống.',
    'chưa đọc được thư mục đích': 'Không truy cập được thư mục lưu. Chọn lại thư mục trên điện thoại rồi tải lại.',
    'chưa tạo được tệp đích': 'Không tạo được tệp ở nơi lưu. Chọn thư mục khác và kiểm tra dung lượng trống.',
    'nơi lưu trả lại tệp đã có': 'Nơi lưu không tạo được tệp mới. Đã dừng để giữ nguyên tệp cũ; chọn thư mục lưu khác.',
    'chọn ít nhất một tệp': 'Chọn ít nhất một tệp trước khi tải về.',
    'đang tải các tệp đã chọn': 'Đang tải một nhóm tệp. Chờ tải xong hoặc nhấn Hủy truyền tệp trước khi bắt đầu lượt mới.',
    'kết nối nas đã thay đổi': 'Kết nối NAS đã thay đổi. Mở lại ảnh từ thư mục hiện tại rồi chỉnh sửa lại.',
    'chưa bật được kết nối nền':
        'Chưa bật được sao lưu nền. Mở lại mục Sao lưu để thử bật kết nối nền.',
    'chưa bật được phát nền': 'Chưa bật được phát nền. Thử lại trong menu video và cho phép thông báo nếu Android yêu cầu.',
    'không giữ được quyền đọc': 'Chọn lại thư mục nguồn trong bộ nhớ điện thoại để cấp quyền đọc cho Sao lưu.',
    'chưa đọc được thư viện ảnh/video': 'Chưa đọc được thư viện ảnh/video. Kiểm tra quyền ảnh/video trong Cài đặt Android rồi thử lại.',
    'chưa lưu được cấu hình phân vùng':
        'Chưa lưu được thiết lập ổ đĩa. Đăng nhập lại mục Ổ đĩa rồi thử lại.',
  };
  for (final item in validation.entries) {
    if (text.contains(item.key)) return item.value;
  }
  if (operation == UserOperation.preview ||
      operation == UserOperation.playback) {
    return explain(
      'Chưa xác định được nguyên nhân. Thử mở lại; nếu vẫn lỗi, tải tệp về để mở bằng ứng dụng khác.',
    );
  }
  if (operation == UserOperation.backup) {
    return explain(
      'Chưa xác định được nguyên nhân. Kiểm tra nguồn và nơi lưu trong mục Sao lưu rồi thử lại.',
    );
  }
  if (operation == UserOperation.subtitle) {
    return explain(
      'Chưa xác định được nguyên nhân. Chọn lại tệp SRT hoặc VTT, tối đa 1 MiB và lưu bằng bảng mã UTF-8 hoặc UTF-16.',
    );
  }
  if (operation == UserOperation.connect) {
    return explain(
      'Ứng dụng chưa xác định được nguyên nhân. Gửi mã chẩn đoán ${safeConnectionDiagnostic(error)} để được hỗ trợ.',
    );
  }
  return explain(
    'Ứng dụng chưa xác định được nguyên nhân. Hãy thử lại; nếu vẫn lỗi, gửi ảnh thông báo kèm thao tác vừa thực hiện để được hỗ trợ.',
  );
}

/// Produces a diagnostic only from fixed, reviewed values. Never return input
/// text, paths, addresses, credentials, URLs, or arbitrary exception names.
String safeConnectionDiagnostic(Object error) {
  final type = switch (error) {
    PlatformException() => 'platform',
    TimeoutException() => 'timeout',
    SocketException() => 'socket',
    StateError() => 'state',
    Exception() => 'exception',
    Error() => 'error',
    _ => 'other',
  };
  final raw = error is PlatformException
      ? error.message ?? ''
      : error.toString();
  final text = raw.toLowerCase();
  const platformCodes = {'NAS', 'NETWORK', 'ROUTER', 'TIMEOUT', 'CANCELLED'};
  final platformCode =
      error is PlatformException &&
          platformCodes.contains(error.code.toUpperCase())
      ? error.code.toUpperCase()
      : 'other';

  const statuses = <String, String>{
    'STATUS_LOGON_FAILURE': '0xc000006d',
    'STATUS_ACCESS_DENIED': '0xc0000022',
    'STATUS_BAD_NETWORK_NAME': '0xc00000cc',
    'STATUS_NETWORK_NAME_DELETED': '0xc00000c9',
    'STATUS_BAD_NETWORK_PATH': '0xc00000be',
    'STATUS_OBJECT_NAME_NOT_FOUND': '0xc0000034',
    'STATUS_OBJECT_NAME_COLLISION': '0xc0000035',
  };
  var protocol = 'none';
  for (final status in statuses.entries) {
    final hex = status.value.substring(2);
    if (text.contains(status.key.toLowerCase()) ||
        RegExp('\\b0x$hex\\b', caseSensitive: false).hasMatch(raw)) {
      protocol = status.key.toLowerCase();
      break;
    }
  }

  final category = protocol != 'none'
      ? 'smb-status'
      : text.contains('route') || text.contains('mạng tailscale')
      ? 'route'
      : text.contains('signing required') || text.contains('message signing')
      ? 'signing-required'
      : text.contains('eof') || text.contains('end of file')
      ? 'eof'
      : text.contains('srvsvc')
      ? 'srvsvc'
      : text.contains('rpc')
      ? 'rpc'
      : text.contains('pipe')
      ? 'pipe'
      : text.contains('invalid response') ||
            text.contains('malformed response') ||
            text.contains('unexpected response')
      ? 'invalid-response'
      : text.contains('unknown status') || text.contains('response error')
      ? 'server-response'
      : text.contains('timeout') || text.contains('deadline exceeded')
      ? 'timeout'
      : text.contains('logon') || text.contains('authentication')
      ? 'authentication'
      : 'other';
  return 'type=$type; code=$platformCode; protocol=$protocol; category=$category';
}

String deleteFailureMessage(
  Object error, {
  required int completed,
  required int total,
  required bool folderIncomplete,
}) =>
    'Đã xóa xong $completed trong $total mục đã chọn. '
    '${readableError(error, operation: UserOperation.delete, includeAction: false)}'
    '${folderIncomplete ? '\nThư mục chưa được xóa hết; một số tệp bên trong có thể đã bị xóa. Làm mới và kiểm tra nội dung còn lại trước khi thử tiếp.' : ''}';

bool isTransientNasFailure(Object error) {
  final text = _errorReason(
    error is PlatformException ? error.message ?? '' : error.toString(),
  );
  return const [
    'nas không phản hồi',
    'mất kết nối nas',
    'connection error:',
    'i/o timeout',
    'context deadline exceeded',
    'connection reset by peer',
    'broken pipe',
  ].any(text.contains);
}

String _errorReason(String raw) {
  final lower = raw.toLowerCase();
  final response = lower.lastIndexOf('response error:');
  // An SMB operation prefix includes a filename. Classify the server's cause,
  // so a file named timeout.jpg does not turn an unknown error into a timeout.
  return response < 0
      ? lower
      : lower.substring(response + 'response error:'.length).trim();
}
