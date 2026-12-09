import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../core/localization.dart';
import '../../data/models/credential.dart';
import '../../widgets/offline_banner.dart';
import 'pin_screen.dart';

/// Sign-in: choose group or individual, enter the username issued by the
/// project, then enter the PIN on the next screen.
///
/// Youths never see staff screens. A credential belongs to exactly one
/// owner (group OR individual) — the toggle decides which kind of
/// credential is being used, and the server enforces it.
class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key});

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  CredentialOwnerType _ownerType = CredentialOwnerType.group;
  final _usernameController = TextEditingController();
  final _formKey = GlobalKey<FormState>();

  @override
  void dispose() {
    _usernameController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    return Scaffold(
      appBar: AppBar(title: Text(strings.t('appTitle'))),
      body: Column(
        children: [
          const OfflineBanner(),
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Icon(
                      Icons.agriculture_outlined,
                      size: 72,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(height: 16),
                    Text(
                      strings.t('appTitle'),
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.headlineMedium,
                    ),
                    const SizedBox(height: 32),
                    SegmentedButton<CredentialOwnerType>(
                      segments: [
                        ButtonSegment(
                          value: CredentialOwnerType.group,
                          label: Text(strings.t('signInAsGroup')),
                          icon: const Icon(Icons.group_outlined),
                        ),
                        ButtonSegment(
                          value: CredentialOwnerType.individual,
                          label: Text(strings.t('signInAsIndividual')),
                          icon: const Icon(Icons.person_outline),
                        ),
                      ],
                      selected: {_ownerType},
                      onSelectionChanged: (selection) {
                        setState(() => _ownerType = selection.first);
                      },
                    ),
                    const SizedBox(height: 24),
                    TextFormField(
                      controller: _usernameController,
                      decoration: InputDecoration(
                        labelText: strings.t('username'),
                        prefixIcon: const Icon(Icons.badge_outlined),
                      ),
                      textInputAction: TextInputAction.next,
                      validator: (value) {
                        if (value == null || value.trim().isEmpty) {
                          return strings.t('required');
                        }
                        return null;
                      },
                    ),
                    const SizedBox(height: 24),
                    ElevatedButton(
                      onPressed: () {
                        if (!_formKey.currentState!.validate()) return;
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) => PinScreen(
                              ownerType: _ownerType,
                              username: _usernameController.text.trim(),
                            ),
                          ),
                        );
                      },
                      child: Text(strings.t('signIn')),
                    ),
                    const SizedBox(height: 16),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        TextButton(
                          onPressed: () => appState.setLocale(AppLocale.en),
                          child: Text(strings.t('english')),
                        ),
                        const Text('|'),
                        TextButton(
                          onPressed: () => appState.setLocale(AppLocale.sw),
                          child: Text(strings.t('kiswahili')),
                        ),
                      ],
                    ),
                    if (appState.isDemoMode) ...[
                      const SizedBox(height: 24),
                      const Divider(),
                      const SizedBox(height: 8),
                      const Text(
                        'Demo accounts — group: kikundi-nakuru-014 / 1234; '
                        'individual: wanjiru-087 / 4321',
                        textAlign: TextAlign.center,
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
