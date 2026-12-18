#!/usr/bin/env python3
"""KDO: give a family member a new 6-digit code (when they forgot theirs).

Run it in Google Cloud Shell, signed in with the Google account that owns the
Firebase project. Only that account is allowed to change someone's code: the
app itself never can, so nobody in the family can take over someone else's profile.
"""
import hashlib, json, os, subprocess, sys, urllib.error, urllib.request

PROJECT = os.environ.get('KDO_PROJECT', 'kdo-famille-a1f2b')
FIRESTORE = os.environ.get('KDO_FIRESTORE', 'https://firestore.googleapis.com/v1')
AUTH = os.environ.get('KDO_AUTH', 'https://identitytoolkit.googleapis.com/v1')
EASY = {'123456', '654321', '012345', '123123', '121212', '000000'}


def family_id(code):
    # Same as the app: SHA-256 of "kdo-family|CODE", first 32 hex characters
    return hashlib.sha256(('kdo-family|' + code).encode()).hexdigest()[:32]


def token():
    if os.environ.get('KDO_TOKEN'):
        return os.environ['KDO_TOKEN']
    try:
        return subprocess.check_output(['gcloud', 'auth', 'print-access-token'], text=True).strip()
    except Exception:
        sys.exit("Impossible d'obtenir ton accès Google. Lance ce script dans Google Cloud Shell.")


def call(url, tok, body=None):
    req = urllib.request.Request(url, method='POST' if body is not None else 'GET',
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + tok, 'x-goog-user-project': PROJECT,
                                          'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors='replace')[:300]
        if e.code in (401, 403):
            sys.exit(f"Refusé par Google ({e.code}). Ouvre Cloud Shell avec le compte Google qui a créé le projet Firebase {PROJECT}.\n{detail}")
        sys.exit(f'Erreur Google ({e.code}) : {detail}')


def ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        sys.exit('\nArrêté.')


def main():
    print('KDO : nouveau code pour un membre de la famille\n')
    tok = token()
    code = ask('Code famille : ').strip().upper().replace(' ', '')
    fid = family_id(code)
    docs = call(f'{FIRESTORE}/projects/{PROJECT}/databases/(default)/documents/families/{fid}/profiles?pageSize=300', tok).get('documents', [])
    people = []
    for d in docs:
        f = d.get('fields', {})
        if f.get('managed', {}).get('booleanValue'):
            continue  # relatives without the app have no code
        people.append((d['name'].rsplit('/', 1)[-1], f.get('name', {}).get('stringValue', '?')))
    if not people:
        sys.exit("Aucun membre trouvé avec ce code famille. Vérifie-le (il s'affiche dans KDO, bouton « Inviter la famille »).")
    people.sort(key=lambda p: p[1].lower())
    print('\nMembres de la famille :')
    for i, (_, name) in enumerate(people, 1):
        print(f'  {i}. {name}')
    default = next((n for _, n in people if n.lower() == 'papy53'), '')
    who = ask(f"\nQui a besoin d'un nouveau code ? (numéro ou prénom){f' [{default}]' if default else ''} : ").strip() or default
    match = [p for i, p in enumerate(people, 1) if who == str(i) or p[1].strip().lower() == who.lower()]
    if len(match) != 1:
        sys.exit(f'« {who} » ne correspond à personne dans la liste.')
    uid, name = match[0]
    pin = ask(f'Nouveau code à 6 chiffres pour {name} : ').strip()
    if not (len(pin) == 6 and pin.isdigit()):
        sys.exit('Le code doit faire exactement 6 chiffres.')
    if len(set(pin)) == 1 or pin in EASY:
        sys.exit('Ce code est trop facile à deviner. Relance et choisis-en un autre.')
    if ask('Retape-le pour confirmer : ').strip() != pin:
        sys.exit("Les deux codes ne sont pas pareils. Rien n'a changé.")
    call(f'{AUTH}/projects/{PROJECT}/accounts:update', tok, {'localId': uid, 'password': f'kdo:{code}:{pin}'})
    print(f"\nC'est fait : {name} peut se connecter avec le code {pin}, sur tous ses appareils.")
    print('Son ancien code ne marche plus. Sa liste et ses réservations ne bougent pas.')


if __name__ == '__main__':
    main()
