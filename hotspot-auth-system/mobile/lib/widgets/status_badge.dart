import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

class StatusBadge extends StatelessWidget {
  final String label;
  final Color background;
  final Color foreground;

  const StatusBadge({
    super.key,
    required this.label,
    required this.background,
    required this.foreground,
  });

  factory StatusBadge.active() => const StatusBadge(
        label: 'Active',
        background: AppColors.successBg,
        foreground: AppColors.success,
      );

  factory StatusBadge.inactive({String label = 'Ended'}) => StatusBadge(
        label: label,
        background: AppColors.surfaceStrong,
        foreground: AppColors.muted,
      );

  factory StatusBadge.admin() => const StatusBadge(
        label: 'Admin',
        background: AppColors.adminBg,
        foreground: AppColors.adminText,
      );

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(AppRadii.full),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          color: foreground,
        ),
      ),
    );
  }
}
