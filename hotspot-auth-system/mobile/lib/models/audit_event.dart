class AuditEvent {
  final int id;
  final String eventType;
  final String message;
  final String? ipAddress;
  final String createdAt;

  AuditEvent({
    required this.id,
    required this.eventType,
    required this.message,
    required this.ipAddress,
    required this.createdAt,
  });

  factory AuditEvent.fromJson(Map<String, dynamic> json) {
    return AuditEvent(
      id: json['id'] as int,
      eventType: json['eventType'] as String,
      message: json['message'] as String,
      ipAddress: json['ipAddress'] as String?,
      createdAt: json['createdAt'] as String,
    );
  }
}
