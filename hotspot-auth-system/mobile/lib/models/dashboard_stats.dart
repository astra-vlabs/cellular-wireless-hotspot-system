class DashboardStats {
  final int totalSessions;
  final int activeSessions;
  final int failedLogins;
  final double avgSessionMinutes;

  DashboardStats({
    required this.totalSessions,
    required this.activeSessions,
    required this.failedLogins,
    required this.avgSessionMinutes,
  });

  factory DashboardStats.fromJson(Map<String, dynamic> json) {
    return DashboardStats(
      totalSessions: json['total_sessions'] as int,
      activeSessions: json['active_sessions'] as int,
      failedLogins: json['failed_logins'] as int,
      avgSessionMinutes: (json['avg_session_minutes'] as num).toDouble(),
    );
  }
}
