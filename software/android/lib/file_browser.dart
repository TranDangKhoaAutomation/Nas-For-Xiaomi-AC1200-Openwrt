import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'media_view.dart';
import 'smb_service.dart';

class NasFileBrowser extends StatefulWidget {
  const NasFileBrowser({
    super.key,
    required this.service,
    required this.shares,
    required this.share,
    required this.path,
    required this.entries,
    required this.busy,
    required this.onShare,
    required this.onOpen,
    required this.onDownload,
    required this.onRename,
    required this.onRemove,
    required this.onUp,
    required this.onNewFolder,
    required this.onUpload,
    required this.onRefresh,
    this.onNavigate,
    this.available,
    this.total,
  });
  final NasService service;
  final List<String> shares;
  final String share, path;
  final List<NasEntry> entries;
  final bool busy;
  final num? available, total;
  final void Function(String) onShare;
  final void Function(NasEntry) onOpen, onDownload, onRename, onRemove;
  final VoidCallback onUp, onNewFolder, onUpload;
  final Future<void> Function() onRefresh;
  final ValueChanged<String>? onNavigate;
  @override
  State<NasFileBrowser> createState() => _NasFileBrowserState();
}

class _NasFileBrowserState extends State<NasFileBrowser> {
  bool grid = true;
  final crumbs = ScrollController();
  static const storage = FlutterSecureStorage();
  @override
  void initState() {
    super.initState();
    storage
        .read(key: 'file-grid')
        .then((value) {
          if (mounted) setState(() => grid = value != 'false');
        })
        .catchError((_) {});
  }

  void changeView(bool next) {
    setState(() => grid = next);
    storage.write(key: 'file-grid', value: '$next').catchError((_) {});
  }

  @override
  void didUpdateWidget(covariant NasFileBrowser oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.path != widget.path) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && crumbs.hasClients) {
          crumbs.jumpTo(crumbs.position.maxScrollExtent);
        }
      });
    }
  }

  @override
  void dispose() {
    crumbs.dispose();
    super.dispose();
  }

  Widget breadcrumb() {
    final parts = widget.path.isEmpty ? <String>[] : widget.path.split('/');
    return Semantics(
      container: true,
      explicitChildNodes: true,
      label: widget.path.isEmpty ? '/' : widget.path,
      child: Row(
        children: [
          IconButton(
            tooltip: widget.onNavigate == null ? 'Thư mục cha' : 'Chia sẻ gốc',
            onPressed: widget.path.isEmpty || widget.busy
                ? null
                : () {
                    if (widget.onNavigate == null) {
                      widget.onUp();
                    } else {
                      widget.onNavigate!('');
                    }
                  },
            icon: const Icon(Icons.home_outlined),
          ),
          Expanded(
            child: SingleChildScrollView(
              controller: crumbs,
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  if (parts.isEmpty)
                    Text(
                      widget.share,
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                  for (var i = 0; i < parts.length; i++) ...[
                    if (i > 0) const Icon(Icons.chevron_right, size: 18),
                    if (i == parts.length - 1)
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8),
                        child: Text(
                          parts[i],
                          style: Theme.of(context).textTheme.titleSmall,
                        ),
                      )
                    else
                      TextButton(
                        onPressed: widget.busy || widget.onNavigate == null
                            ? null
                            : () => widget.onNavigate!(
                                parts.take(i + 1).join('/'),
                              ),
                        child: Text(parts[i]),
                      ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  String child(String name) =>
      widget.path.isEmpty ? name : '${widget.path}/$name';
  Widget preview(NasEntry entry, {bool large = false}) => NasPreview(
    service: widget.service,
    entry: entry,
    path: child(entry.name),
    large: large,
  );
  Widget menu(NasEntry entry) => PopupMenuButton<String>(
    enabled: !widget.busy,
    tooltip: 'Thao tác',
    onSelected: (value) {
      if (value == 'open') widget.onOpen(entry);
      if (value == 'download') widget.onDownload(entry);
      if (value == 'rename') widget.onRename(entry);
      if (value == 'delete') widget.onRemove(entry);
    },
    itemBuilder: (_) => [
      if (!entry.isDirectory &&
          filePreviewKind(entry.name) != FilePreviewKind.unsupported)
        const PopupMenuItem(value: 'open', child: Text('Xem trực tuyến')),
      if (!entry.isDirectory)
        const PopupMenuItem(value: 'download', child: Text('Tải xuống')),
      const PopupMenuItem(value: 'rename', child: Text('Đổi tên')),
      const PopupMenuItem(value: 'delete', child: Text('Xóa')),
    ],
  );
  Widget item(NasEntry entry) {
    if (!grid) {
      return ListTile(
        leading: SizedBox(
          width: 44,
          height: 44,
          child: ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: preview(entry),
          ),
        ),
        title: Text(entry.name, maxLines: 2, overflow: TextOverflow.ellipsis),
        subtitle: Text(entry.isDirectory ? 'Thư mục' : formatBytes(entry.size)),
        onTap: widget.busy ? null : () => widget.onOpen(entry),
        trailing: menu(entry),
      );
    }
    return Material(
      type: MaterialType.transparency,
      child: InkWell(
        onTap: widget.busy ? null : () => widget.onOpen(entry),
        child: Column(
          children: [
            Expanded(
              child: Container(
                color: Theme.of(context).colorScheme.surfaceContainerLow,
                width: double.infinity,
                child: preview(entry, large: true),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(10, 6, 0, 6),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          entry.name,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                        const SizedBox(height: 3),
                        Text(
                          entry.isDirectory
                              ? 'Thư mục'
                              : formatBytes(entry.size),
                          style: Theme.of(context).textTheme.bodySmall
                              ?.copyWith(
                                color: Theme.of(context)
                                    .colorScheme
                                    .onSurfaceVariant,
                              ),
                        ),
                      ],
                    ),
                  ),
                  SizedBox(width: 32, child: menu(entry)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 8, 8),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DropdownButton<String>(
                    isExpanded: true,
                    value: widget.shares.contains(widget.share)
                        ? widget.share
                        : null,
                    items: widget.shares
                        .map(
                          (s) => DropdownMenuItem(
                            value: s,
                            child: Text(
                              s,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: widget.busy ? null : (s) => widget.onShare(s!),
                  ),
                  Tooltip(
                    message:
                        '${widget.entries.length} mục${widget.available == null ? '' : ' · ${formatBytes(widget.available)} trống / ${formatBytes(widget.total)}'}',
                    child: Text(
                      '${widget.entries.length} mục${widget.available == null ? '' : ' · ${formatBytes(widget.available)} trống / ${formatBytes(widget.total)}'}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            IconButton(
              tooltip: grid ? 'Danh sách' : 'Lưới',
              onPressed: () => changeView(!grid),
              icon: Icon(grid ? Icons.view_list_outlined : Icons.grid_view),
            ),
            IconButton(
              tooltip: 'Làm mới',
              onPressed: widget.busy ? null : () => widget.onRefresh(),
              icon: const Icon(Icons.refresh),
            ),
            PopupMenuButton<String>(
              tooltip: 'Thêm',
              enabled: !widget.busy,
              onSelected: (value) {
                if (value == 'folder') widget.onNewFolder();
                if (value == 'upload') widget.onUpload();
              },
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'folder', child: Text('Tạo thư mục')),
                PopupMenuItem(value: 'upload', child: Text('Tải lên')),
              ],
            ),
          ],
        ),
      ),
      if (widget.path.isNotEmpty)
        Padding(
          padding: const EdgeInsets.fromLTRB(8, 0, 8, 8),
          child: breadcrumb(),
        ),
      Expanded(
        child: widget.entries.isEmpty
            ? const Center(child: Text('Thư mục trống'))
            : RefreshIndicator(
                onRefresh: widget.onRefresh,
                child: grid
                    ? GridView.builder(
                        key: PageStorageKey(
                          'nas-grid:${widget.share}:${widget.path}',
                        ),
                        padding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
                        gridDelegate: SliverGridDelegateWithMaxCrossAxisExtent(
                          maxCrossAxisExtent: 190,
                          childAspectRatio:
                              MediaQuery.orientationOf(context) ==
                                      Orientation.landscape &&
                                  MediaQuery.textScalerOf(context).scale(1) <
                                      1.4
                              ? 1.15
                              : .86,
                          crossAxisSpacing: 8,
                          mainAxisSpacing: 8,
                        ),
                        itemCount: widget.entries.length,
                        itemBuilder: (_, i) => item(widget.entries[i]),
                      )
                    : ListView.separated(
                        key: PageStorageKey(
                          'nas-list:${widget.share}:${widget.path}',
                        ),
                        itemCount: widget.entries.length,
                        separatorBuilder: (_, _) =>
                            const Divider(height: 1, indent: 68),
                        itemBuilder: (_, i) => item(widget.entries[i]),
                      ),
              ),
      ),
    ],
  );
}
