import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../services/auth_store.dart';
import 'login_screen.dart';
import 'logs_screen.dart';
import 'sessions_screen.dart';
import 'users_screen.dart';

class ShellScreen extends StatefulWidget {
  const ShellScreen({super.key});

  @override
  State<ShellScreen> createState() => _ShellScreenState();
}

class _ShellScreenState extends State<ShellScreen> {
  final _authStore = AuthStore();
  ApiClient? _client;
  String _username = '';
  int _index = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final token = await _authStore.readToken();
    final baseUrl = await _authStore.readBaseUrl();
    final username = await _authStore.readUsername();
    if (!mounted) return;
    setState(() {
      _client = ApiClient(baseUrl: baseUrl, token: token);
      _username = username ?? '';
    });
  }

  Future<void> _logout() async {
    await _authStore.clearSession();
    if (!mounted) return;
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const LoginScreen()),
      (route) => false,
    );
  }

  static const _titles = ['Sessions', 'Users', 'Logs'];

  @override
  Widget build(BuildContext context) {
    final client = _client;
    if (client == null) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    final pages = [
      SessionsScreen(client: client),
      UsersScreen(client: client),
      LogsScreen(client: client),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_index]),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 8),
            child: Center(
              child: Text(
                _username,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          ),
          IconButton(
            icon: const Icon(Icons.logout),
            tooltip: 'Sign out',
            onPressed: _logout,
          ),
        ],
      ),
      body: IndexedStack(index: _index, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.wifi_outlined), label: 'Sessions'),
          NavigationDestination(icon: Icon(Icons.people_outline), label: 'Users'),
          NavigationDestination(icon: Icon(Icons.history_outlined), label: 'Logs'),
        ],
      ),
    );
  }
}
