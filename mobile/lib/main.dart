import 'package:flutter/material.dart';

void main() {
  runApp(const OptomApp());
}

class OptomApp extends StatelessWidget {
  const OptomApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Optom.uz',
      theme: ThemeData(useMaterial3: true, colorSchemeSeed: Colors.blue),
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
            Text('Optom.uz', style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold)),
            SizedBox(height: 8),
            Text('Loyiha Phase 1 — Project setup bosqichida.'),
          ],
        ),
      ),
    );
  }
}
