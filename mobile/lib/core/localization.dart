/// Hand-rolled EN/SW strings (no codegen) so the app builds without
/// `flutter gen-l10n`. Every user-facing string in the app must come from
/// here — never hard-code English in a widget.
///
/// Add a key to both maps when adding UI text. Kiswahili translations were
/// written for this project; have a native speaker review them before the
/// first training cohort (see README).
enum AppLocale { en, sw }

class AppStrings {
  AppStrings(this.locale);
  final AppLocale locale;

  static const Map<String, Map<AppLocale, String>> _strings = {
    'appTitle': {
      AppLocale.en: 'Youth Agri',
      AppLocale.sw: 'Kilimo cha Vijana',
    },
    'signIn': {AppLocale.en: 'Sign in', AppLocale.sw: 'Ingia'},
    'signInAsGroup': {
      AppLocale.en: 'Sign in as a group',
      AppLocale.sw: 'Ingia kama kikundi',
    },
    'signInAsIndividual': {
      AppLocale.en: 'Sign in as an individual',
      AppLocale.sw: 'Ingia kama mtu binafsi',
    },
    'username': {AppLocale.en: 'Username', AppLocale.sw: 'Jina la mtumiaji'},
    'pin': {AppLocale.en: 'PIN', AppLocale.sw: 'PIN'},
    'enterPin': {
      AppLocale.en: 'Enter your 4-digit PIN',
      AppLocale.sw: 'Weka PIN yako ya tarakimu 4',
    },
    'wrongCredentials': {
      AppLocale.en: 'Wrong username or PIN. Try again.',
      AppLocale.sw: 'Jina au PIN si sahihi. Jaribu tena.',
    },
    'accountLocked': {
      AppLocale.en:
          'This account is locked after too many tries. Ask your field officer for help.',
      AppLocale.sw:
          'Akaunti hii imefungwa baada ya majaribio mengi. Muulize afisa wako wa shamba.',
    },
    'home': {AppLocale.en: 'Home', AppLocale.sw: 'Nyumbani'},
    'myForms': {AppLocale.en: 'My forms', AppLocale.sw: 'Fomu zangu'},
    'myReports': {AppLocale.en: 'My reports', AppLocale.sw: 'Ripoti zangu'},
    'notifications': {
      AppLocale.en: 'Notifications',
      AppLocale.sw: 'Arifa',
    },
    'settings': {AppLocale.en: 'Settings', AppLocale.sw: 'Mipangilio'},
    'nextReportDue': {
      AppLocale.en: 'Next report due',
      AppLocale.sw: 'Ripoti inayofuata',
    },
    'dueToday': {AppLocale.en: 'Due today', AppLocale.sw: 'Inafaa leo'},
    'dueTomorrow': {
      AppLocale.en: 'Due tomorrow',
      AppLocale.sw: 'Inafaa kesho',
    },
    'overdue': {AppLocale.en: 'Overdue', AppLocale.sw: 'Imechelewa'},
    'dueInDays': {
      AppLocale.en: 'Due in {days} days',
      AppLocale.sw: 'Inafaa baada ya siku {days}',
    },
    'noReportsDue': {
      AppLocale.en: 'No reports due. Well done!',
      AppLocale.sw: 'Hakuna ripoti inayofaa. Hongera!',
    },
    'startReport': {
      AppLocale.en: 'Start report',
      AppLocale.sw: 'Anza ripoti',
    },
    'saveDraft': {
      AppLocale.en: 'Save draft',
      AppLocale.sw: 'Hifadhi rasimu',
    },
    'sendReport': {
      AppLocale.en: 'Send report',
      AppLocale.sw: 'Tuma ripoti',
    },
    'draftSaved': {
      AppLocale.en: 'Draft saved on this phone.',
      AppLocale.sw: 'Rasimu imehifadhiwa kwenye simu hii.',
    },
    'queuedToSend': {
      AppLocale.en: 'Saved. It will send when you have signal.',
      AppLocale.sw: 'Imehifadhiwa. Itatumwa ukiwa na mtandao.',
    },
    'reportSent': {
      AppLocale.en: 'Report sent.',
      AppLocale.sw: 'Ripoti imetumwa.',
    },
    'offline': {
      AppLocale.en: 'Offline — your work is saved on this phone.',
      AppLocale.sw: 'Hakuna mtandao — kazi yako imehifadhiwa kwenye simu hii.',
    },
    'online': {AppLocale.en: 'Online', AppLocale.sw: 'Mtandao upo'},
    'syncing': {AppLocale.en: 'Sending…', AppLocale.sw: 'Inatuma…'},
    'pendingToSend': {
      AppLocale.en: '{count} waiting to send',
      AppLocale.sw: '{count} zinasubiri kutumwa',
    },
    'demoBanner': {
      AppLocale.en: 'DEMO DATA — not live',
      AppLocale.sw: 'DATA YA MAJARIBIO — si ya kweli',
    },
    'takePhoto': {
      AppLocale.en: 'Take a photo',
      AppLocale.sw: 'Piga picha',
    },
    'getLocation': {
      AppLocale.en: 'Get my location',
      AppLocale.sw: 'Pata mahali nilipo',
    },
    'required': {
      AppLocale.en: 'This is required.',
      AppLocale.sw: 'Hii inahitajika.',
    },
    'queryFromStaff': {
      AppLocale.en: 'Question from staff',
      AppLocale.sw: 'Swali kutoka kwa wafanyakazi',
    },
    'accepted': {AppLocale.en: 'Accepted', AppLocale.sw: 'Imekubaliwa'},
    'queried': {
      AppLocale.en: 'Needs a fix',
      AppLocale.sw: 'Inahitaji kurekebishwa',
    },
    'received': {AppLocale.en: 'Received', AppLocale.sw: 'Imepokelewa'},
    'draft': {AppLocale.en: 'Draft', AppLocale.sw: 'Rasimu'},
    'waitingToSend': {
      AppLocale.en: 'Waiting to send',
      AppLocale.sw: 'Inasubiri kutumwa',
    },
    'language': {AppLocale.en: 'Language', AppLocale.sw: 'Lugha'},
    'english': {AppLocale.en: 'English', AppLocale.sw: 'Kiingereza'},
    'kiswahili': {AppLocale.en: 'Kiswahili', AppLocale.sw: 'Kiswahili'},
    'signOut': {AppLocale.en: 'Sign out', AppLocale.sw: 'Toka'},
    'signOutSharedPhone': {
      AppLocale.en: 'Sign out — another person can sign in on this phone.',
      AppLocale.sw: 'Toka — mtu mwingine anaweza kuingia kwenye simu hii.',
    },
    'dataIsStale': {
      AppLocale.en: 'Forms last updated {date}. Connect to refresh.',
      AppLocale.sw: 'Fomu zilisasiswa {date}. Unganisha ili kusasisha.',
    },
    'retry': {AppLocale.en: 'Try again', AppLocale.sw: 'Jaribu tena'},
    'cancel': {AppLocale.en: 'Cancel', AppLocale.sw: 'Ghairi'},
    'ok': {AppLocale.en: 'OK', AppLocale.sw: 'Sawa'},
    'observedOn': {
      AppLocale.en: 'Date observed',
      AppLocale.sw: 'Tarehe uliyoona',
    },
  };

  String t(String key, [Map<String, String> params = const {}]) {
    var value = _strings[key]?[locale] ?? _strings[key]?[AppLocale.en] ?? key;
    for (final entry in params.entries) {
      value = value.replaceAll('{${entry.key}}', entry.value);
    }
    return value;
  }
}
