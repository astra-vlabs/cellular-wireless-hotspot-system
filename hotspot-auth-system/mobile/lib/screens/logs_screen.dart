import 'package:flutter/material.dart';

import '../models/audit_event.dart';
import '../models/hotspot_session.dart';
import '../services/api_client.dart';
import '../theme/app_theme.dart';
import '../widgets/empty_state.dart';
import '../widgets/status_badge.dart';

class LogsScreen extends StatefulWidget {
  final ApiClient client;

  const LogsScreen({super.key, required this.client});

  @override
  State<LogsScreen> createState() => _LogsScreenState();
}

class _LogsScreenState extends State<LogsScreen> with SingleTickerProviderStateMixin {
  late final TabController _tabController;
  List<HotspotSession> _history = [];
  List<AuditEvent> _events = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    _refresh();
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.client.fetchLogs();
      if (!mounted) return;
      setState(() {
        _history = result.sessions;
        _events = result.events;
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (e) {
      setState(() => _error = 'Could not load logs.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          color: AppColors.canvas,
          child: TabBar(
            controller: _tabController,
            labelColor: AppColors.primary,
            unselectedLabelColor: AppColors.muted,
            indicatorColor: AppColors.primary,
            tabs: const [
              Tab(text: 'Session history'),
              Tab(text: 'Event log'),
            ],
          ),
        ),
        Expanded(
          child: _loading && _events.isEmpty && _history.isEmpty
              ? const Center(child: CircularProgressIndicator())
              : _error != null
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(_error!, style: const TextStyle(color: AppColors.errorText)),
                          const SizedBox(height: AppSpacing.base),
                          ElevatedButton(onPressed: _refresh, child: const Text('Retry')),
                        ],
                      ),
                    )
                  : TabBarView(
                      controller: _tabController,
                      children: [
                        _buildSessionHistory(),
                        _buildEventLog(),
                      ],
                    ),
        ),
      ],
    );
  }

  Widget _buildSessionHistory() {
    if (_history.isEmpty) {
      return const EmptyState(message: 'No session history yet.');
    }
    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView.separated(
        padding: const EdgeInsets.all(AppSpacing.base),
        itemCount: _history.length,
        separatorBuilder: (context, index) => const SizedBox(height: AppSpacing.sm),
        itemBuilder: (context, index) {
          final s = _history[index];
          return Card(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.base),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Text(s.username, style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(width: AppSpacing.sm),
                      s.active ? StatusBadge.active() : StatusBadge.inactive(),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xxs),
                  Text('${s.ipAddress} · ${s.sessionStart} → ${s.sessionEnd ?? "ongoing"}',
                      style: const TextStyle(fontSize: 13, color: AppColors.muted)),
                  if (s.endReason != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 2),
                      child: Text('Reason: ${s.endReason}',
                          style: const TextStyle(fontSize: 12, color: AppColors.mutedSoft)),
                    ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildEventLog() {
    if (_events.isEmpty) {
      return const EmptyState(message: 'No events logged yet.');
    }
    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView.separated(
        padding: const EdgeInsets.all(AppSpacing.base),
        itemCount: _events.length,
        separatorBuilder: (context, index) => const Divider(height: AppSpacing.base),
        itemBuilder: (context, index) {
          final e = _events[index];
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(e.eventType,
                      style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                  Text(e.createdAt, style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                ],
              ),
              const SizedBox(height: 2),
              Text(e.message, style: const TextStyle(fontSize: 14, color: AppColors.body)),
            ],
          );
        },
      ),
    );
  }
}
