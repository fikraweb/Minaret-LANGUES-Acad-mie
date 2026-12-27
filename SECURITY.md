# Security and data protection

## Registration identity review

A public registration is **not proof of a guardian’s identity**. Every new enrolment starts as an independent provisional pupil and is marked `pending`. There is no public lookup of existing identities and no creation of identity aliases from submitted contact details. Existing enrolments are marked `legacy` without altering their data or links. The database default remains `legacy` for compatibility with a container running the previous release during rollout; the new app explicitly writes `pending`. Do not roll back to the insecure registration behavior after rollout; use a forward fix when possible. Legacy associations may predate verified review; have the authorized administrator review any suspicious historical records manually.

The superuser opens the family registration dossier, chooses **Vérifier l’identité / مراجعة الهوية**, checks legal guardianship and contact information through a trusted offline channel, then explicitly selects the separate new dossier or an eligible matching existing pupil. There is no automatic link or destructive merge. The action records a Django admin log entry. If an existing pupil is selected, only the pending enrolment is linked; the unused provisional trial is cancelled, never deleted, and any prior trial remains intact. Active or previously verified provisional trials require manual handling. Verify new identities before confirming their trial. Regular staff must have related-model view/change access to see guardian and trial data; these permissions should be assigned individually according to job duties.

## Deployment hardening

- Maintain strong unique administrator passwords; enable MFA/Cloudflare Access for the admin, including the alternate workers.dev ingress, or disable that ingress. Never put credentials in Git. Confirm the initial bootstrap secrets have been removed after account creation.
- Keep Axes, temporary independent login rate windows, public-form size/rate checks and receipt quotas. For additional bot protection configure an edge rate limiter or Turnstile only after verifying the integration on a safe test deployment; do not block legitimate registration when unconfigured.
- Public pages enforce a CSP with nonce-protected structured data; admin enforces framing, object, base and form action restrictions while allowing its framework scripts. Review a stricter admin policy in staging before enforcing script restrictions. No cameras/microphone/geolocation/payment permissions are needed on this site.
- CVs remain private, served as attachments to authorized staff. Size and basic PDF format are checked; this is **not** malware scanning. Add a private scanner/quarantine workflow before opening externally supplied files. Do not upload CVs to an unapproved external scanner.
- Confirm TLS, least-privilege DB access (separate migration role where feasible), encrypted backups and a restore drill. Do not test with production records or real email/WhatsApp delivery.

## Retention and deletion (administrator process, no automatic deletion)

Maintain an approved schedule for rejected/expired applications and CVs, inactive accounts, contact records, and student/guardian data and exports. Record a purpose and a deletion/review date for each category; restrict backup access and expiration. Verify authorized guardians before handling access/correction/deletion requests. Review completed trial records and retention obligations with the owner before deletion/anonymization. Keep audited decisions and do not automatically purge current records. Review the public privacy notice to reflect the approved schedule and providers.
