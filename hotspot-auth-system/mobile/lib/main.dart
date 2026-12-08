import 'package:flutter/material.dart';

import 'screens/login_screen.dart';
import 'screens/shell_screen.dart';
import 'services/auth_store.dart';
import 'theme/app_theme.dart';

void main() {
  runApp(const HotspotAdminApp());
}

class HotspotAdminApp extends StatelessWidget {
  const HotspotAdminApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Hotspot Admin',
      debugShowCheckedModeBanner: false,
      theme: buildAppTheme(),
      home: const AuthGate(),
    );
  }
}

class AuthGate extends StatefulWidget {
  const AuthGate({super.key});

  @override
  State<AuthGate> createState() => _AuthGateState();
}

class _AuthGateState extends State<AuthGate> {
  final _authStore = AuthStore();
  bool _checking = true;
  bool _hasToken = false;

  @override
  void initState() {
    super.initState();
    _authStore.readToken().then((token) {
      if (!mounted) return;
      setState(() {
        _hasToken = token != null && token.isNotEmpty;
        _checking = false;
      });
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_checking) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    return _hasToken ? const ShellScreen() : const LoginScreen();
  }
}
