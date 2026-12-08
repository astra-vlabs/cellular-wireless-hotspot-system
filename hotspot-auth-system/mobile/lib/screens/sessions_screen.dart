import 'package:flutter/material.dart';

import '../models/dashboard_stats.dart';
import '../models/hotspot_session.dart';
import '../services/api_client.dart';
import '../theme/app_theme.dart';
import '../widgets/empty_state.dart';
import '../widgets/stat_tile.dart';
import '../widgets/status_badge.dart';

class SessionsScreen extends StatefulWidget {
  final ApiClient client;

  const SessionsScreen({super.key, required this.client});

  @override
  State<SessionsScreen> createState() => _SessionsScreenState();
}

class _SessionsScreenState extends State<SessionsScreen> {
  DashboardStats? _stats;
  List<HotspotSession> _sessions = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.client.fetchStats(),
        widget.client.fetchActiveSessions(),
      ]);
      if (!mounted) return;
      setState(() {
        _stats = results[0] as DashboardStats;
        _sessions = results[1] as List<HotspotSession>;
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (e) {
      setState(() => _error = 'Could not load sessions.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _revoke(HotspotSession session) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Revoke session?'),
        content: Text('${session.username} (${session.ipAddress}) will be disconnected.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Revoke', style: TextStyle(color: AppColors.errorText)),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    try {
      await widget.client.revokeSession(session.id);
      await _refresh();
    } on ApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading && _stats == null) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(_error!, style: const TextStyle(color: AppColors.errorText)),
            const SizedBox(height: AppSpacing.base),
            ElevatedButton(onPressed: _refresh, child: const Text('Retry')),
          ],
        ),
      );
    }

    final stats = _stats!;

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(AppSpacing.base),
        children: [
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: AppSpacing.base,
            crossAxisSpacing: AppSpacing.base,
            childAspectRatio: 1.6,
            children: [
              StatTile(value: '${stats.activeSessions}', label: 'Active sessions'),
              StatTile(value: '${stats.totalSessions}', label: 'Total sessions'),
              StatTile(value: stats.avgSessionMinutes.toStringAsFixed(1), label: 'Avg. session (min)'),
              StatTile(value: '${stats.failedLogins}', label: 'Failed logins'),
            ],
          ),
          const SizedBox(height: AppSpacing.lg),
          Text('Active sessions', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: AppSpacing.sm),
          if (_sessions.isEmpty)
            const EmptyState(message: 'No active sessions right now.', icon: Icons.wifi_off_outlined)
          else
            ..._sessions.map((s) => Card(
                  margin: const EdgeInsets.only(bottom: AppSpacing.sm),
                  child: Padding(
                    padding: const EdgeInsets.all(AppSpacing.base),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Text(s.username, style: Theme.of(context).textTheme.titleMedium),
                                  const SizedBox(width: AppSpacing.sm),
                                  StatusBadge.active(),
                                ],
                              ),
                              const SizedBox(height: AppSpacing.xxs),
                              Text('${s.ipAddress} · started ${s.sessionStart}',
                                  style: const TextStyle(fontSize: 13, color: AppColors.muted)),
                            ],
                          ),
                        ),
                        TextButton(
                          onPressed: () => _revoke(s),
                          style: TextButton.styleFrom(foregroundColor: AppColors.errorText),
                          child: const Text('Revoke'),
                        ),
                      ],
                    ),
                  ),
                )),
        ],
      ),
    );
  }
}
