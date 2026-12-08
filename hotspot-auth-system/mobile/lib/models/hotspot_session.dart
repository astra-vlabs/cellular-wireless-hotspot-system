class HotspotSession {
  final int id;
  final String username;
  final String ipAddress;
  final String? macAddress;
  final String sessionStart;
  final String lastSeen;
  final String? sessionEnd;
  final bool active;
  final String? endReason;

  HotspotSession({
    required this.id,
    required this.username,
    required this.ipAddress,
    required this.macAddress,
    required this.sessionStart,
    required this.lastSeen,
    required this.sessionEnd,
    required this.active,
    required this.endReason,
  });

  factory HotspotSession.fromJson(Map<String, dynamic> json) {
    return HotspotSession(
      id: json['id'] as int,
      username: json['username'] as String,
      ipAddress: json['ipAddress'] as String,
      macAddress: json['macAddress'] as String?,
      sessionStart: json['sessionStart'] as String,
      lastSeen: json['lastSeen'] as String,
      sessionEnd: json['sessionEnd'] as String?,
      active: json['active'] as bool,
      endReason: json['endReason'] as String?,
    );
  }
}
