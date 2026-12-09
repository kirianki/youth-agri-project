/// A youth reporting credential (backend: `accounts.YouthCredential`,
/// design §7.2).
///
/// Exactly one owner: either an individual youth OR a group — never both,
/// never neither. The app never sees staff credentials; a youth token is
/// hard-limited to the `/api/v1/youth/` namespace.
enum CredentialOwnerType { individual, group }

class YouthCredential {
  const YouthCredential({
    required this.id,
    required this.username,
    required this.ownerType,
    required this.displayName,
    this.youthId,
    this.groupId,
    this.regionId,
    this.regionName,
    this.groupName,
  });

  factory YouthCredential.fromJson(Map<String, dynamic> json) {
    final ownerType = json['owner_type'] as String? ?? 'individual';
    return YouthCredential(
      id: json['id'] as String? ?? '',
      username: json['username'] as String? ?? '',
      ownerType: ownerType == 'group'
          ? CredentialOwnerType.group
          : CredentialOwnerType.individual,
      displayName:
          (json['display_name'] as String?) ??
          (json['username'] as String? ?? ''),
      youthId: json['youth'] as String?,
      groupId: json['group'] as String?,
      regionId: json['region'] as String?,
      regionName: json['region_name'] as String?,
      groupName: json['group_name'] as String?,
    );
  }

  final String id;
  final String username;
  final CredentialOwnerType ownerType;
  final String displayName;

  /// Set only when [ownerType] is individual.
  final String? youthId;

  /// Set only when [ownerType] is group.
  final String? groupId;

  final String? regionId;
  final String? regionName;
  final String? groupName;

  bool get isGroup => ownerType == CredentialOwnerType.group;

  /// The owner id the backend expects on submissions (exactly one set).
  String? get ownerId => isGroup ? groupId : youthId;

  Map<String, dynamic> toJson() => {
    'id': id,
    'username': username,
    'owner_type': isGroup ? 'group' : 'individual',
    'display_name': displayName,
    'youth': youthId,
    'group': groupId,
    'region': regionId,
    'region_name': regionName,
    'group_name': groupName,
  };

  /// Enforces the backend check constraint `ck_credential_exactly_one_owner`.
  bool get isValidOwner =>
      isGroup ? (groupId != null && youthId == null) : (youthId != null && groupId == null);
}

/// A signed-in session. The token is stored in secure storage only
/// (see [LocalStore]); it is never written to the Hive boxes or logs.
class YouthSession {
  const YouthSession({
    required this.credential,
    required this.token,
    required this.signedInAt,
    this.tokenExpiresAt,
  });

  final YouthCredential credential;
  final String token;
  final DateTime signedInAt;
  final DateTime? tokenExpiresAt;

  bool get isExpired =>
      tokenExpiresAt != null && DateTime.now().isAfter(tokenExpiresAt!);
}
