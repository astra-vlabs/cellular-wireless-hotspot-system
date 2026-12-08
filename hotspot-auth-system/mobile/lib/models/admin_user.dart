class AdminUser {
  final int id;
  final String username;
  final bool isAdmin;
  final bool disabled;
  final String createdAt;

  AdminUser({
    required this.id,
    required this.username,
    required this.isAdmin,
    required this.disabled,
    required this.createdAt,
  });

  factory AdminUser.fromJson(Map<String, dynamic> json) {
    return AdminUser(
      id: json['id'] as int,
      username: json['username'] as String,
      isAdmin: json['isAdmin'] as bool,
      disabled: json['disabled'] as bool,
      createdAt: json['createdAt'] as String,
    );
  }
}
