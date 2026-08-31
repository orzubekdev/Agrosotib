import 'package:flutter/material.dart';

void main() {
  runApp(const AgrosotibApp());
}

class AgrosotibApp extends StatelessWidget {
  const AgrosotibApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Agrosotib',
      theme: ThemeData(useMaterial3: true, colorSchemeSeed: Colors.green),
      home: const _PlaceholderHome(),
    );
  }
}

class _PlaceholderHome extends StatelessWidget {
  const _PlaceholderHome();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Agrosotib', style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold)),
            SizedBox(height: 8),
            Text('Loyiha Phase 1 — Project setup bosqichida.'),
          ],
        ),
      ),
    );
  }
}
