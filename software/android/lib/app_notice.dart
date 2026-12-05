import 'package:flutter/material.dart';

/// Short-lived feedback floats above navigation; long explanations stay in a
/// standard, scrollable Material dialog opened deliberately by the user.
void showAppNotice(
  BuildContext context,
  String message, {
  bool error = false,
  String? actionLabel,
  VoidCallback? onAction,
}) {
  WidgetsBinding.instance.addPostFrameCallback((_) {
    if (!context.mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    final colors = Theme.of(context).colorScheme;
    messenger.clearSnackBars();
    messenger.showSnackBar(
      SnackBar(
        behavior: SnackBarBehavior.floating,
        duration: Duration(seconds: error || onAction != null ? 10 : 5),
        persist: MediaQuery.accessibleNavigationOf(context),
        showCloseIcon: true,
        closeIconColor: colors.onInverseSurface,
        backgroundColor: colors.inverseSurface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        margin: const EdgeInsets.all(12),
        content: Row(
          children: [
            Icon(
              error ? Icons.info_outline : Icons.check_circle_outline,
              color: colors.inversePrimary,
              size: 22,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                message,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(color: colors.onInverseSurface),
              ),
            ),
          ],
        ),
        action: actionLabel != null && onAction != null && !error
            ? SnackBarAction(label: actionLabel, onPressed: onAction)
            : error || message.length > 100
            ? SnackBarAction(
                label: 'Chi tiết',
                onPressed: () {
                  messenger.hideCurrentSnackBar();
                  if (!context.mounted) return;
                  showDialog<void>(
                    context: context,
                    builder: (context) => AlertDialog(
                      title: const Text('Chi tiết thông báo'),
                      scrollable: true,
                      content: Text(message),
                      actions: [
                        TextButton(
                          onPressed: () => Navigator.pop(context),
                          child: const Text('Đóng'),
                        ),
                      ],
                    ),
                  );
                },
              )
            : null,
      ),
    );
  });
  WidgetsBinding.instance.scheduleFrame();
}
