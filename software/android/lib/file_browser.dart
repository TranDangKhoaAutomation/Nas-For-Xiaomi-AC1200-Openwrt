import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'media_view.dart';
import 'smb_service.dart';
import 'media_library.dart';
import 'app_notice.dart';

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
    this.onDownloadSelection,
    this.onRemoveSelection,
    this.onSelectionMode,
    this.clearSelectionToken = 0,
    this.available,
    this.total,
    this.library,
    this.onOpenPhotos,
    this.onTrash,
    this.onUsePhotoFolder,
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
  final ValueChanged<List<NasEntry>>? onDownloadSelection, onRemoveSelection;
  final ValueChanged<bool>? onSelectionMode;
  final int clearSelectionToken;
  final MediaLibrary? library;
  final void Function(NasEntry, List<NasEntry>)? onOpenPhotos;
  final VoidCallback? onTrash, onUsePhotoFolder;
  @override
  State<NasFileBrowser> createState() => _NasFileBrowserState();
}

class _NasFileBrowserState extends State<NasFileBrowser> {
  bool grid = true;
  bool photoMode = false;
  MediaSort order = MediaSort.name;
  bool selecting = false;
  final selected = <String>{};
  final search = TextEditingController();
  String kind = 'all';
  final crumbs = ScrollController();
  static const storage = FlutterSecureStorage();
  @override
  void initState() {
    super.initState();
    widget.library?.addListener(libraryChanged);
    unawaited(widget.library?.ready);
    Future.wait([
          storage.read(key: 'file-photo-mode'),
          storage.read(key: 'file-sort'),
        ])
        .then((values) {
          if (mounted) {
            setState(() {
              photoMode = values[0] == 'true';
              order =
                  MediaSort.values
                      .where((e) => e.name == values[1])
                      .firstOrNull ??
                  MediaSort.name;
            });
          }
        })
        .catchError((_) {});
    storage
        .read(key: 'file-grid')
        .then((value) {
          if (mounted) setState(() => grid = value != 'false');
        })
        .catchError((_) {});
  }

  void libraryChanged() {
    if (!mounted) return;
    final hadSelection = selected.isNotEmpty;
    setState(() {
      selected.retainAll(visible.map((e) => e.name));
      if (hadSelection && selected.isEmpty) selecting = false;
    });
    if (hadSelection && !selecting) widget.onSelectionMode?.call(false);
  }

  String identity(NasEntry e) =>
      mediaIdentity(widget.service, widget.share, child(e.name), e);
  bool favorite(NasEntry e) => widget.library?.contains(identity(e)) ?? false;
  bool media(NasEntry e) =>
      !e.isDirectory && (isImage(e.name) || isVideo(e.name));
  Future<void> favorites(List<NasEntry> entries) async {
    try {
      await widget.library?.toggleAll(entries.where(media).map(identity));
    } catch (e) {
      if (mounted) showAppNotice(context, readableError(e), error: true);
    }
  }

  void sortBy(MediaSort next) {
    setState(() => order = next);
    unawaited(
      storage.write(key: 'file-sort', value: next.name).catchError((_) {}),
    );
  }

  Future<void> chooseSort() => showDialog<void>(
    context: context,
    builder: (dialog) => SimpleDialog(
      title: const Text('Sắp xếp'),
      children: [
        for (final e in mediaSortNames.entries)
          SimpleDialogOption(
            onPressed: () {
              sortBy(e.key);
              Navigator.pop(dialog);
            },
            child: Row(
              children: [
                Expanded(child: Text(e.value)),
                if (e.key == order) const Icon(Icons.check),
              ],
            ),
          ),
      ],
    ),
  );

  void photoView() {
    setState(() {
      photoMode = !photoMode;
      if (photoMode) {
        grid = true;
        order = MediaSort.newest;
      }
    });
    unawaited(
      storage
          .write(key: 'file-photo-mode', value: '$photoMode')
          .catchError((_) {}),
    );
    unawaited(
      storage.write(key: 'file-sort', value: order.name).catchError((_) {}),
    );
  }

  void changeView(bool next) {
    setState(() => grid = next);
    storage.write(key: 'file-grid', value: '$next').catchError((_) {});
  }

  @override
  void didUpdateWidget(covariant NasFileBrowser oldWidget) {
    super.didUpdateWidget(oldWidget);
    final hadSelection = selected.isNotEmpty;
    if (oldWidget.library != widget.library) {
      oldWidget.library?.removeListener(libraryChanged);
      widget.library?.addListener(libraryChanged);
      unawaited(widget.library?.ready);
    }
    if (oldWidget.clearSelectionToken != widget.clearSelectionToken ||
        oldWidget.path != widget.path ||
        oldWidget.share != widget.share) {
      selecting = false;
      selected.clear();
      if (oldWidget.path != widget.path || oldWidget.share != widget.share) {
        search.clear();
        kind = 'all';
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) widget.onSelectionMode?.call(false);
        });
      }
    }
    selected.retainAll(visible.map((e) => e.name));
    if (hadSelection && selected.isEmpty && selecting) {
      selecting = false;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) widget.onSelectionMode?.call(false);
      });
    }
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
    widget.library?.removeListener(libraryChanged);
    crumbs.dispose();
    search.dispose();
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
  void selectionMode(bool value) {
    if (value) {
      FocusScope.of(context).unfocus();
    }
    setState(() {
      selecting = value;
      if (!value) selected.clear();
    });
    widget.onSelectionMode?.call(value);
  }

  void toggle(NasEntry entry) {
    if (widget.busy) return;
    FocusScope.of(context).unfocus();
    setState(() {
      selecting = true;
      if (!selected.add(entry.name)) selected.remove(entry.name);
    });
    widget.onSelectionMode?.call(true);
  }

  void openEntry(NasEntry entry) {
    FocusScope.of(context).unfocus();
    if (isImage(entry.name) && widget.onOpenPhotos != null) {
      widget.onOpenPhotos!(
        entry,
        visible.where((e) => !e.isDirectory && isImage(e.name)).toList(),
      );
    } else {
      widget.onOpen(entry);
    }
  }

  List<NasEntry> get picked =>
      visible.where((e) => selected.contains(e.name)).toList();
  List<NasEntry> get visible => sortMediaEntries(
    filterNasEntries(
      widget.entries,
      search.text,
      kind == 'favorite' ? 'all' : kind,
    ).where(
      (e) => (!photoMode || media(e)) && (kind != 'favorite' || favorite(e)),
    ),
    order,
  );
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
      if (value == 'open') openEntry(entry);
      if (value == 'download') widget.onDownload(entry);
      if (value == 'rename') widget.onRename(entry);
      if (value == 'delete') widget.onRemove(entry);
      if (value == 'favorite') unawaited(favorites([entry]));
    },
    itemBuilder: (_) => [
      if (!entry.isDirectory &&
          filePreviewKind(entry.name) != FilePreviewKind.unsupported)
        const PopupMenuItem(value: 'open', child: Text('Xem trực tuyến')),
      if (!entry.isDirectory)
        const PopupMenuItem(value: 'download', child: Text('Tải xuống')),
      if (media(entry) && widget.library != null)
        PopupMenuItem(
          value: 'favorite',
          child: Text(favorite(entry) ? 'Bỏ yêu thích' : 'Yêu thích'),
        ),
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
        selected: selected.contains(entry.name),
        onTap: widget.busy
            ? null
            : () => selecting ? toggle(entry) : openEntry(entry),
        onLongPress: widget.busy ? null : () => toggle(entry),
        trailing: selecting
            ? Checkbox(
                value: selected.contains(entry.name),
                onChanged: widget.busy ? null : (_) => toggle(entry),
              )
            : menu(entry),
      );
    }
    return Semantics(
      label: photoMode ? entry.name : null,
      child: Material(
        type: MaterialType.transparency,
        child: InkWell(
          onTap: widget.busy
              ? null
              : () => selecting ? toggle(entry) : openEntry(entry),
          onLongPress: widget.busy ? null : () => toggle(entry),
          child: Column(
            children: [
              Expanded(
                child: Container(
                  color: Theme.of(context).colorScheme.surfaceContainerLow,
                  width: double.infinity,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      preview(entry, large: true),
                      if (favorite(entry))
                        const Positioned(
                          left: 6,
                          bottom: 6,
                          child: Icon(
                            Icons.favorite,
                            size: 18,
                            color: Colors.white,
                          ),
                        ),
                      if (selecting)
                        Positioned(
                          top: 0,
                          right: 0,
                          child: Checkbox(
                            value: selected.contains(entry.name),
                            onChanged: widget.busy
                                ? null
                                : (_) => toggle(entry),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              if (!photoMode)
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
                      if (!selecting) SizedBox(width: 32, child: menu(entry)),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final displayed = visible;
    final chosen = picked;
    final headers = <Widget>[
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
              tooltip: photoMode ? 'Duyệt tệp' : 'Thư viện ảnh',
              onPressed: widget.busy || selecting ? null : photoView,
              icon: Icon(
                photoMode
                    ? Icons.folder_outlined
                    : Icons.photo_library_outlined,
              ),
            ),
            IconButton(
              tooltip: grid ? 'Danh sách' : 'Lưới',
              onPressed: () {
                if (photoMode) {
                  photoView();
                }
                changeView(!grid);
              },
              icon: Icon(grid ? Icons.view_list_outlined : Icons.grid_view),
            ),
            IconButton(
              tooltip: 'Làm mới',
              onPressed: widget.busy ? null : () => widget.onRefresh(),
              icon: const Icon(Icons.refresh),
            ),
            PopupMenuButton<String>(
              tooltip: 'Thêm',
              enabled: !widget.busy && !selecting,
              onSelected: (value) {
                if (value == 'folder') widget.onNewFolder();
                if (value == 'upload') widget.onUpload();
                if (value == 'select') selectionMode(true);
                if (value == 'trash') widget.onTrash?.call();
                if (value == 'photos-here') widget.onUsePhotoFolder?.call();
                if (value == 'sort') unawaited(chooseSort());
              },
              itemBuilder: (_) => [
                const PopupMenuItem(
                  value: 'folder',
                  child: Text('Tạo thư mục'),
                ),
                const PopupMenuItem(value: 'upload', child: Text('Tải lên')),
                const PopupMenuItem(value: 'select', child: Text('Chọn nhiều')),
                const PopupMenuItem(value: 'sort', child: Text('Sắp xếp')),
                if (widget.onUsePhotoFolder != null)
                  const PopupMenuItem(
                    value: 'photos-here',
                    child: Text('Thư viện ảnh ở đây'),
                  ),
                if (widget.onTrash != null)
                  const PopupMenuItem(value: 'trash', child: Text('Thùng rác')),
              ],
            ),
          ],
        ),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
        child: TextField(
          controller: search,
          readOnly: selecting,
          canRequestFocus: !selecting,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            labelText: 'Tìm trong thư mục',
            hintText: 'Tên tệp hoặc dd/mm/yyyy',
            prefixIcon: const Icon(Icons.search),
            suffixIcon: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (search.text.isNotEmpty)
                  IconButton(
                    tooltip: 'Xóa tìm kiếm',
                    onPressed: selecting ? null : () => setState(search.clear),
                    icon: const Icon(Icons.close),
                  ),
                PopupMenuButton<String>(
                  tooltip: 'Lọc loại tệp',
                  enabled: !selecting && !widget.busy,
                  initialValue: kind,
                  onSelected: (value) => setState(() => kind = value),
                  icon: Icon(
                    kind == 'all' ? Icons.filter_list : Icons.filter_alt,
                  ),
                  itemBuilder: (_) => [
                    for (final value in fileKinds.entries)
                      CheckedPopupMenuItem(
                        value: value.key,
                        checked: kind == value.key,
                        child: Text(value.value),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
      if (kind != 'all' || search.text.isNotEmpty)
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
          child: Align(
            alignment: Alignment.centerLeft,
            child: Text(
              '${displayed.length}/${widget.entries.length} mục · ${fileKinds[kind]}',
            ),
          ),
        ),
      if (selecting)
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8),
          child: Row(
            children: [
              if (widget.onSelectionMode == null)
                IconButton(
                  tooltip: 'Bỏ chọn',
                  onPressed: widget.busy ? null : () => selectionMode(false),
                  icon: const Icon(Icons.close),
                ),
              Expanded(
                child: Text(
                  '${chosen.length} đã chọn',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              if (widget.library != null && chosen.any(media))
                IconButton(
                  tooltip: chosen.where(media).every(favorite)
                      ? 'Bỏ yêu thích các mục đã chọn'
                      : 'Yêu thích các mục đã chọn',
                  onPressed: widget.busy ? null : () => favorites(chosen),
                  icon: const Icon(Icons.favorite_border),
                ),
              IconButton(
                tooltip: 'Chọn tất cả mục đang hiển thị',
                onPressed: widget.busy || displayed.isEmpty
                    ? null
                    : () => setState(() {
                        if (displayed.every((e) => selected.contains(e.name))) {
                          selected.removeAll(displayed.map((e) => e.name));
                        } else {
                          selected.addAll(displayed.map((e) => e.name));
                        }
                      }),
                icon: const Icon(Icons.select_all),
              ),
              IconButton(
                tooltip: chosen.any((e) => e.isDirectory)
                    ? 'Mở thư mục để chọn tệp cần tải'
                    : 'Tải các tệp đã chọn',
                onPressed:
                    widget.busy ||
                        chosen.isEmpty ||
                        chosen.any((e) => e.isDirectory) ||
                        widget.onDownloadSelection == null
                    ? null
                    : () => widget.onDownloadSelection!(chosen),
                icon: const Icon(Icons.download_outlined),
              ),
              IconButton(
                tooltip: 'Xóa các mục đã chọn',
                onPressed:
                    widget.busy ||
                        chosen.isEmpty ||
                        widget.onRemoveSelection == null
                    ? null
                    : () => widget.onRemoveSelection!(chosen),
                icon: const Icon(Icons.delete_outline),
              ),
            ],
          ),
        ),
      if (widget.path.isNotEmpty)
        Padding(
          padding: const EdgeInsets.fromLTRB(8, 0, 8, 8),
          child: breadcrumb(),
        ),
    ];
    final listing = displayed.isEmpty
        ? Center(
            child: Text(
              widget.entries.isEmpty ? 'Thư mục trống' : 'Không có mục phù hợp',
            ),
          )
        : RefreshIndicator(
            onRefresh: widget.onRefresh,
            child: photoMode
                ? photoListing(displayed)
                : grid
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
                              MediaQuery.textScalerOf(context).scale(1) < 1.4
                          ? 1.15
                          : .86,
                      crossAxisSpacing: 8,
                      mainAxisSpacing: 8,
                    ),
                    itemCount: displayed.length,
                    itemBuilder: (_, i) => item(displayed[i]),
                  )
                : ListView.separated(
                    key: PageStorageKey(
                      'nas-list:${widget.share}:${widget.path}',
                    ),
                    itemCount: displayed.length,
                    separatorBuilder: (_, _) =>
                        const Divider(height: 1, indent: 68),
                    itemBuilder: (_, i) => item(displayed[i]),
                  ),
          );
    return LayoutBuilder(
      builder: (context, constraints) {
        if (constraints.maxHeight < 380) {
          return SingleChildScrollView(
            primary: false,
            child: Column(
              children: [
                ...headers,
                SizedBox(
                  height: constraints.maxHeight < 260
                      ? 260
                      : constraints.maxHeight,
                  child: PrimaryScrollController.none(child: listing),
                ),
              ],
            ),
          );
        }
        return Column(
          children: [
            ...headers,
            Expanded(child: listing),
          ],
        );
      },
    );
  }

  Widget photoListing(List<NasEntry> entries) {
    if (order == MediaSort.name || order == MediaSort.size) {
      return GridView.builder(
        key: PageStorageKey('nas-photos:${widget.share}:${widget.path}'),
        padding: const EdgeInsets.all(4),
        gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
          maxCrossAxisExtent: 140,
          crossAxisSpacing: 3,
          mainAxisSpacing: 3,
        ),
        itemCount: entries.length,
        itemBuilder: (_, i) => item(entries[i]),
      );
    }
    final groups = <DateTime, List<NasEntry>>{};
    for (final e in entries) {
      final d = e.modified.toLocal();
      final day = DateTime(d.year, d.month, d.day);
      (groups[day] ??= []).add(e);
    }
    return CustomScrollView(
      key: PageStorageKey('nas-photos:${widget.share}:${widget.path}'),
      slivers: [
        for (final group in groups.entries) ...[
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
              child: Text(
                'Sửa: ${MaterialLocalizations.of(context).formatFullDate(group.key)}',
                style: Theme.of(context).textTheme.titleSmall,
              ),
            ),
          ),
          SliverPadding(
            padding: const EdgeInsets.symmetric(horizontal: 4),
            sliver: SliverGrid(
              gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                maxCrossAxisExtent: 140,
                crossAxisSpacing: 3,
                mainAxisSpacing: 3,
              ),
              delegate: SliverChildBuilderDelegate(
                (_, i) => item(group.value[i]),
                childCount: group.value.length,
              ),
            ),
          ),
        ],
        const SliverToBoxAdapter(child: SizedBox(height: 16)),
      ],
    );
  }
}

const fileKinds = {
  'all': 'Tất cả',
  'image': 'Ảnh',
  'video': 'Video',
  'audio': 'Âm thanh',
  'document': 'Tài liệu',
  'folder': 'Thư mục',
  'favorite': 'Yêu thích',
};
final _searchAccents = <String, RegExp>{
  'a': RegExp('[àáạảãâầấậẩẫăằắặẳẵ]'),
  'e': RegExp('[èéẹẻẽêềếệểễ]'),
  'i': RegExp('[ìíịỉĩ]'),
  'o': RegExp('[òóọỏõôồốộổỗơờớợởỡ]'),
  'u': RegExp('[ùúụủũưừứựửữ]'),
  'y': RegExp('[ỳýỵỷỹ]'),
  'd': RegExp('đ'),
};
String _searchName(String value) {
  var result = value.toLowerCase();
  for (final entry in _searchAccents.entries) {
    result = result.replaceAll(entry.value, entry.key);
  }
  return result;
}

List<NasEntry> filterNasEntries(
  List<NasEntry> entries,
  String query,
  String kind,
) {
  final needle = _searchName(query.trim());
  return entries.where((entry) {
    final date = entry.modified.toLocal();
    String two(int n) => n.toString().padLeft(2, '0');
    final dates = date.year > 1970
        ? '${date.year}-${two(date.month)}-${two(date.day)} ${two(date.day)}/${two(date.month)}/${date.year}'
        : '';
    if (!_searchName(entry.name).contains(needle) && !dates.contains(needle)) {
      return false;
    }
    if (kind == 'all') return true;
    if (kind == 'folder') return entry.isDirectory;
    if (entry.isDirectory) return false;
    final type = filePreviewKind(entry.name);
    return switch (kind) {
      'image' => type == FilePreviewKind.image,
      'video' => type == FilePreviewKind.video,
      'audio' => type == FilePreviewKind.audio,
      'document' => {
        FilePreviewKind.text,
        FilePreviewKind.pdf,
        FilePreviewKind.office,
      }.contains(type),
      _ => false,
    };
  }).toList();
}
