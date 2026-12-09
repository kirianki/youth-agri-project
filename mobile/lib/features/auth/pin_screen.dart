import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../core/result.dart';
import '../../data/models/credential.dart';

/// PIN entry (second step of sign-in).
///
/// The PIN is never stored on the device. After too many wrong tries the
/// server locks the credential and the youth is told to ask their field
/// officer — the app never tells them how many tries are left.
class PinScreen extends StatefulWidget {
  const PinScreen({required this.ownerType, required this.username, super.key});

  final CredentialOwnerType ownerType;
  final String username;

  @override
  State<PinScreen> createState() => _PinScreenState();
}

class _PinScreenState extends State<PinScreen> {
  final _pinController = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _pinController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final pin = _pinController.text.trim();
    if (pin.length < 4) {
      setState(() => _error = 'PIN must be at least 4 digits.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final appState = context.read<AppState>();
    final result = await appState.signIn(
      ownerType: widget.ownerType,
      username: widget.username,
      pin: pin,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    switch (result) {
      case Ok():
        // _Root in app.dart switches to HomeScreen on sign-in.
        Navigator.of(context).popUntil((route) => route.isFirst);
      case Err(error: final error):
        setState(() {
          _error = error.kind == AppErrorKind.unauthorized
              ? appState.strings.t('wrongCredentials')
              : error.message.isNotEmpty
              ? error.message
              : appState.strings.t('wrongCredentials');
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final strings = context.watch<AppState>().strings;
    return Scaffold(
      appBar: AppBar(title: Text(widget.username)),
      body: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              strings.t('enterPin'),
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 24),
            TextField(
              controller: _pinController,
              decoration: InputDecoration(
                labelText: strings.t('pin'),
                prefixIcon: const Icon(Icons.lock_outline),
                errorText: _error,
              ),
              keyboardType: TextInputType.number,
              obscureText: true,
              maxLength: 6,
              autofocus: true,
              onSubmitted: (_) => _submit(),
            ),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _busy ? null : _submit,
              child: _busy
                  ? const SizedBox(
                      height: 24,
                      width: 24,
                      child: CircularProgressIndicator(),
                    )
                  : Text(strings.t('signIn')),
            ),
          ],
        ),
      ),
    );
  }
}
