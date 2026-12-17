import os
import re
import hashlib
from urllib.parse import quote
from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file, make_response
import json
from web3 import Web3, HTTPProvider
from datetime import datetime, timedelta
import pickle
import jwt

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'nexus-jwt-secret-change-in-production')
JWT_COOKIE_NAME = 'auth_token'
JWT_EXPIRY_HOURS = 24
JWT_ALGORITHM = 'HS256'

global details
details = ''
global user_id

# Use single contract address for both read and write so admin stats and requests stay in sync
KYC_CONTRACT_ADDRESS = '0x58DbE8FB3Bc4F0dE9A75E2061fB705543fFC5c85'

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
CERTIFICATES_DIR = os.path.join(DATA_DIR, 'certificates')


def _create_jwt(username, role):
    """Create a JWT token with sub=username and role (candidate|recruiter|admin)."""
    payload = {
        'sub': username,
        'role': role,
        'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS),
        'iat': datetime.utcnow(),
    }
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm=JWT_ALGORITHM)


def _decode_jwt(token):
    """Decode and validate JWT; return payload dict or None."""
    if not token:
        return None
    try:
        payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def _get_jwt_payload():
    """Get JWT payload from request cookie if present and valid."""
    token = request.cookies.get(JWT_COOKIE_NAME)
    return _decode_jwt(token)


def _admin_path(path):
    """True if path is an admin-only route (requires admin JWT)."""
    if not path or path == '/':
        return False
    admin_prefixes = ('/AdminDashboard', '/AdminScreen', '/Users', '/CheckUser', '/Analytics', '/admin/', '/SubmitStatus')
    return path.startswith(admin_prefixes) and not path.startswith('/AdminLogin')


@app.before_request
def _require_admin_for_admin_routes():
    if request.path.startswith('/static/'):
        return
    if _admin_path(request.path) and not _is_admin_logged_in():
        return redirect(url_for('AdminLogin'))


def _job_key(job):
    """Unique key for a job (recruiter + role + skills + experience + location)."""
    r = (job.get('recruiter') or '').replace('#', '-').replace('|', '-')
    ro = (job.get('role') or '').replace('#', '-').replace('|', '-')
    s = (job.get('skills') or '').replace('#', '-').replace('|', '-')[:100]
    e = (job.get('experience') or '').replace('#', '-').replace('|', '-')[:50]
    l = (job.get('location') or '').replace('#', '-').replace('|', '-')[:50]
    return '|'.join([r, ro, s, e, l])


def _get_account_contract():
    """Return (web3, contract) for account contract writes."""
    blockchain_address = 'http://127.0.0.1:7545'
    web3 = Web3(HTTPProvider(blockchain_address))
    web3.eth.defaultAccount = web3.eth.accounts[0]
    with open('KYC.json') as f:
        contract_json = json.load(f)
    contract = web3.eth.contract(address=KYC_CONTRACT_ADDRESS, abi=contract_json['abi'])
    return web3, contract


def _set_account_data(full_content):
    """Set account contract (certificate hash) to full_content. Overwrites entire storage."""
    try:
        web3, contract = _get_account_contract()
        tx = contract.functions.setCertificateHash(full_content).transact()
        web3.eth.waitForTransactionReceipt(tx)
    except Exception:
        pass


def _read_account_lines():
    """Read account contract and return list of non-empty lines."""
    try:
        read_details('account')
        return [r for r in (details or '').split('\n') if r.strip()]
    except Exception:
        return []


def _write_account_lines(lines):
    """Write list of lines to account contract (full replace)."""
    content = '\n'.join(lines) if lines else ''
    _set_account_data(content)


def _load_applications():
    """Load applications from blockchain (account contract). Latest per (candidate, job_key) only."""
    seen = {}
    for row in _read_account_lines():
        if not row.startswith('application#'):
            continue
        parts = row.split('#', 5)
        if len(parts) < 5:
            continue
        candidate, recruiter, status, job_key = parts[1], parts[2], parts[3], parts[4]
        raw_ts = (parts[5] or '').strip()
        # Keep only datetime part (YYYY-MM-DD HH:MM:SS) in case extra data was concatenated (e.g. missing newline)
        ts_match = re.match(r'^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})', raw_ts)
        timestamp = ts_match.group(1) if ts_match else (raw_ts[:19] if len(raw_ts) >= 19 and raw_ts[4] == '-' and raw_ts[7] == '-' else raw_ts)
        seen[(candidate, job_key)] = {'candidate': candidate, 'recruiter': recruiter, 'job_key': job_key, 'status': status, 'timestamp': timestamp}
    return list(seen.values())


def _save_applications(lst):
    """Save applications to blockchain: replace all application# lines, keep other lines."""
    lines = [r for r in _read_account_lines() if not r.startswith('application#')]
    for a in lst:
        ts = a.get('timestamp', '') or ''
        line = 'application#%s#%s#%s#%s#%s' % (
            a.get('candidate', ''),
            a.get('recruiter', ''),
            a.get('status', 'applied'),
            a.get('job_key', ''),
            ts,
        )
        lines.append(line)
    _write_account_lines(lines)


def get_candidate_application_status(username, job):
    """Return 'applied' | 'accepted' | 'rejected' or None."""
    key = _job_key(job)
    for app in _load_applications():
        if app.get('candidate') == username and app.get('job_key') == key:
            return app.get('status')
    return None


def get_candidate_applications_map(username):
    """Return dict job_key -> status for candidate."""
    out = {}
    for app in _load_applications():
        if app.get('candidate') == username:
            out[app.get('job_key', '')] = app.get('status', 'applied')
    return out


def get_occupation_from_adduser(username):
    """Get occupation (target role) for candidate from adduser row."""
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip() or not row.startswith('adduser#'):
                continue
            parts = row.split('#')
            if len(parts) >= 6 and parts[1] == username:
                n = len(parts)
                role = (parts[-3].strip().lower() if n >= 17 else (parts[-2].strip().lower() if n >= 16 else (parts[-1].strip().lower() if n >= 15 else 'candidate')))
                if role == 'recruiter':
                    return ''
                return parts[5] or ''
    except Exception:
        pass
    return ''

def get_blocked_usernames():
    """Read blocked usernames from blockchain (account contract)."""
    out = set()
    for row in _read_account_lines():
        if row.startswith('blocked#'):
            parts = row.split('#', 1)
            if len(parts) >= 2:
                out.add(parts[1].strip())
    return out


def get_deleted_usernames():
    """Read deleted usernames from blockchain (account contract)."""
    out = set()
    for row in _read_account_lines():
        if row.startswith('deleted#'):
            parts = row.split('#', 1)
            if len(parts) >= 2:
                out.add(parts[1].strip())
    return out


def _account_remove_line(prefix, value):
    """Remove one line that equals prefix#value from account contract; keep all other lines."""
    lines = [r for r in _read_account_lines() if r != (prefix + '#' + value)]
    _write_account_lines(lines)

def read_details(contract_type):
    global details
    details = ""
    print(contract_type+"======================")
    blockchain_address = 'http://127.0.0.1:7545'
    web3 = Web3(HTTPProvider(blockchain_address))
    web3.eth.defaultAccount = web3.eth.accounts[0]
    compiled_contract_path = 'KYC.json'
    with open(compiled_contract_path) as file:
        contract_json = json.load(file)
        contract_abi = contract_json['abi']
    file.close()
    contract = web3.eth.contract(address=KYC_CONTRACT_ADDRESS, abi=contract_abi)
    if contract_type == 'adduser':
        details = contract.functions.getCandidateData().call()
    if contract_type == 'account':
        details = contract.functions.getCertificateHash().call()
    if contract_type == 'status':
        details = contract.functions.getVerificationStatus().call()
    if len(details) > 0:
        if 'empty' in details:
            details = details[5:len(details)]    
    print(details)    

def save_data_blockchain(current_data, contract_type):
    global details
    global contract
    details = ""
    blockchain_address = 'http://127.0.0.1:7545'
    web3 = Web3(HTTPProvider(blockchain_address))

    account = web3.eth.accounts[0]   # ✅ correct way

    web3.eth.defaultAccount = web3.eth.accounts[0]
    compiled_contract_path = 'KYC.json'
    with open(compiled_contract_path) as file:
        contract_json = json.load(file)
        contract_abi = contract_json['abi']
    file.close()
    contract = web3.eth.contract(address=KYC_CONTRACT_ADDRESS, abi=contract_abi)
    read_details(contract_type)
    if contract_type == 'adduser':
        details += current_data
        msg = contract.functions.addCandidateData(details).transact({
            'from': account
        })
        tx_receipt = web3.eth.wait_for_transaction_receipt(msg)
    if contract_type == 'account':
        details += current_data
        msg = contract.functions.setCertificateHash(details).transact(
                {
                    'from': account
                }       
        )

        tx_receipt = web3.eth.wait_for_transaction_receipt(msg)
    if contract_type == 'status':
        details += current_data
        msg = contract.functions.setVerificationStatus(details).transact({
            'from': account
        })
        tx_receipt = web3.eth.wait_for_transaction_receipt(msg)


def generate_certificate_hash(file_content):
    return hashlib.sha256(file_content).hexdigest()


def get_candidate_certificates(username):
    """Return list of certificate dicts (name, hash, date, status) for the candidate from account contract."""
    certs = []
    if not username:
        return certs
    try:
        read_details('account')
        for row in (details.split('\n') if details else []):
            if not row.strip() or row.startswith('resume#') or row.startswith('interview#') or row.startswith('blocked#') or row.startswith('deleted#') or row.startswith('application#'):
                continue
            parts = row.split('#')
            if len(parts) >= 5 and parts[0] == username:
                certs.append({
                    'name': parts[1] if len(parts) > 1 else '—',
                    'hash': parts[2] if len(parts) > 2 else '—',
                    'date': parts[3] if len(parts) > 3 else '—',
                    'status': parts[4].strip() if len(parts) > 4 else '—',
                })
    except Exception:
        pass
    return certs


def get_candidate_resume(username):
    """Get latest extracted resume for candidate from blockchain (account contract). Returns dict or None."""
    try:
        from ml_services.resume_extractor import decode_resume_from_blockchain
        read_details('account')
        latest_ts = ''
        latest_payload = None
        for row in (details.split('\n') if details else []):
            if not row.strip() or not row.startswith('resume#'):
                continue
            parts = row.split('#', 3)
            if len(parts) < 4 or parts[1] != username:
                continue
            payload = parts[2]
            ts = parts[3].strip()
            if ts > latest_ts:
                latest_ts = ts
                latest_payload = payload
        if latest_payload:
            return decode_resume_from_blockchain(latest_payload)
    except Exception:
        pass
    return None


def save_resume_to_blockchain(username, base64_payload):
    """Append resume line to account contract."""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    data = "resume#%s#%s#%s\n" % (username, base64_payload, timestamp)
    save_data_blockchain(data, 'account')


def get_candidate_analytics(username):
    """Return analytics for a candidate: certs_count, interviews_count, jobs_available, recent_certs, recent_interviews."""
    stats = {'certs_count': 0, 'interviews_count': 0, 'jobs_available': 0, 'recent_certs': [], 'recent_interviews': []}
    if not username:
        return stats
    try:
        read_details('account')
        certs = []
        interviews = []
        for row in (details.split('\n') if details else []):
            if not row.strip():
                continue
            if row.startswith('interview#'):
                parts = row.split('#')
                if len(parts) >= 3 and parts[1] == username:
                    stats['interviews_count'] += 1
                    skill = parts[5].strip() if len(parts) > 5 else 'Mock interview'
                    interviews.append({
                        'score': parts[2] if len(parts) > 2 else '—',
                        'date': parts[4] if len(parts) > 4 else '—',
                        'skill': skill or 'Mock interview',
                    })
            else:
                parts = row.split('#')
                if len(parts) >= 4 and parts[0] == username:
                    stats['certs_count'] += 1
                    certs.append({'name': parts[1] if len(parts) > 1 else '—', 'date': parts[3] if len(parts) > 3 else '—'})
        stats['recent_certs'] = certs[-5:][::-1]
        stats['recent_interviews'] = interviews[-5:][::-1]
    except Exception:
        pass
    try:
        read_details('adduser')
        for row in (details.split('\n') if details else []):
            if row.strip() and row.startswith('job#'):
                stats['jobs_available'] += 1
    except Exception:
        pass
    return stats


@app.route('/LoginAction', methods=['POST'])
def login_action():
    global details
    global user_id
    if request.method == 'POST':
        username = request.form['t1']
        password = request.form['t2']
        if username in get_blocked_usernames():
            return render_template('candidate/Login.html', msg='Account is blocked. Contact admin.')
        if username in get_deleted_usernames():
            return render_template('candidate/Login.html', msg='Account removed. Contact admin.')
        status = 'none'
        read_details("status")
        rows = details.split("\n")
        for i in range(len(rows)-1):
            arr = rows[i].split("#")
            if arr[0] == "accepted":
                if arr[1] == username and arr[2] == password:
                    status = 'success'
                    user_id = username
                    break
        if status == 'success':
            if get_user_role_from_adduser(username) == 'recruiter':
                return render_template('candidate/Login.html', msg='This account is a recruiter. Please use Recruiter Login.')
            token = _create_jwt(username, 'candidate')
            context = "Welcome " + username
            stats = get_candidate_analytics(username)
            response = make_response(render_template('candidate/UserScreen.html', msg=context, username=username, stats=stats))
            response.set_cookie(JWT_COOKIE_NAME, token, httponly=True, max_age=JWT_EXPIRY_HOURS * 3600, samesite='Lax')
            return response
        else:
            context = 'Invalid login details'
            return render_template('candidate/Login.html', msg=context) 

def get_recruiter_stats():
    """Compute verification stats for recruiter/admin dashboard. Excludes deleted users from verified count."""
    total_users = 0
    pending_kyc = 0
    verified_users = 0
    total_jobs = 0
    deleted = get_deleted_usernames()
    try:
        read_details('adduser')
        adduser_rows = [r for r in details.split('\n') if r.strip()]
        usernames_in_adduser = set()
        for row in adduser_rows:
            if row.startswith('adduser#'):
                parts = row.split('#')
                if len(parts) >= 2:
                    usernames_in_adduser.add(parts[1])
            elif row.startswith('job#'):
                total_jobs += 1
        total_users = len(usernames_in_adduser)
        read_details('status')
        status_rows = [r for r in details.split('\n') if r.strip()]
        usernames_with_status = set()
        for row in status_rows:
            parts = row.split('#')
            if len(parts) >= 2:
                uname = parts[1]
                if parts[0] == 'accepted' and uname not in deleted:
                    verified_users += 1
                usernames_with_status.add(uname)
        pending_kyc = len(usernames_in_adduser - usernames_with_status)
    except Exception:
        pass
    return {'total_users': total_users, 'pending_kyc': pending_kyc, 'verified_users': verified_users, 'total_jobs': total_jobs}


def get_recent_activities(limit=10):
    """Build recent activity list from verification status (accepted users). Excludes deleted."""
    deleted = get_deleted_usernames()
    activities = []
    try:
        read_details('status')
        rows = [r.strip() for r in (details or '').split('\n') if r.strip()]
        accepted = []
        for row in reversed(rows):
            parts = row.split('#')
            if len(parts) >= 2 and parts[0] == 'accepted' and parts[1] not in deleted:
                accepted.append(parts[1])
        for username in accepted[:limit]:
            activities.append({
                'icon': 'user-check',
                'title': 'User verified',
                'description': '{} can now log in.'.format(username),
                'time': 'Recent',
            })
    except Exception:
        pass
    return activities


def _current_recruiter_username():
    """Read logged-in recruiter username from JWT cookie only."""
    payload = _get_jwt_payload()
    if payload and payload.get('role') == 'recruiter':
        return payload.get('sub')
    return None


def _tokenize_text(value):
    text = (value or '').lower()
    for ch in [',', '.', ';', ':', '/', '\\', '-', '_', '(', ')', '[', ']', '{', '}', '|']:
        text = text.replace(ch, ' ')
    return set([w for w in text.split() if len(w) > 1])


def _job_matches_candidate(job_item, candidate_item):
    role = (job_item.get('role') or '').lower().strip()
    skills = (job_item.get('skills') or '').lower().strip()
    candidate_occ = (candidate_item.get('occupation') or '').lower().strip()
    candidate_exp = (candidate_item.get('inrange') or '').lower().strip()
    if not role and not skills:
        return False
    candidate_profile = ('%s %s' % (candidate_occ, candidate_exp)).strip()
    if not candidate_profile:
        return False
    if role and (role in candidate_profile or candidate_occ in role):
        return True
    job_tokens = _tokenize_text('%s %s' % (role, skills))
    candidate_tokens = _tokenize_text(candidate_profile)
    return len(job_tokens.intersection(candidate_tokens)) > 0


def get_recruiter_job_applications(recruiter_username):
    """
    Build recruiter applications from posted jobs by matching accepted candidates
    to job role/skills using candidate occupation/experience fields.
    """
    jobs = []
    total_applications = 0
    deleted = get_deleted_usernames()
    candidate_status_map = get_candidate_status_map()
    candidate_rows = {}
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 6 and parts[0] == 'job':
                if recruiter_username and parts[1] != recruiter_username:
                    continue
                jobs.append({
                    'recruiter': parts[1],
                    'role': parts[2],
                    'skills': parts[3],
                    'experience': parts[4],
                    'location': parts[5],
                    'applications': [],
                    'applications_count': 0,
                })
            elif len(parts) >= 14 and parts[0] == 'adduser':
                username = parts[1]
                n = len(parts)
                role = (parts[-3].strip().lower() if n >= 17 else (parts[-2].strip().lower() if n >= 16 else (parts[-1].strip().lower() if n >= 15 else 'candidate')))
                if role != 'recruiter':
                    role = 'recruiter' if username.lower().startswith('recruiter') else 'candidate'
                if role == 'candidate' and username not in deleted:
                    candidate_rows[username] = {
                        'username': username,
                        'first_name': parts[3] if n > 3 else '',
                        'last_name': parts[4] if n > 4 else '',
                        'occupation': parts[5] if n > 5 else '',
                        'inrange': parts[6] if n > 6 else '',
                        'email': parts[12] if n > 12 else '',
                        'status': candidate_status_map.get(username, 'pending'),
                    }
    except Exception:
        pass
    accepted_candidates = [c for c in candidate_rows.values() if c.get('status') == 'accepted']
    for job in jobs:
        matched = []
        for candidate in accepted_candidates:
            if _job_matches_candidate(job, candidate):
                matched.append(candidate)
        job['applications'] = matched
        job['applications_count'] = len(matched)
        total_applications += len(matched)
    return jobs, total_applications


def get_recruiter_analytics(recruiter_username=None):
    """Return recruiter dashboard analytics with candidate pipeline and jobs."""
    analytics = {
        'total_candidates': 0,
        'verified_candidates': 0,
        'pending_candidates': 0,
        'declined_candidates': 0,
        'jobs_posted': 0,
        'my_jobs_posted': 0,
        'certificates_uploaded': 0,
        'mock_interviews': 0,
        'my_applications_count': 0,
        'jobs_with_applications': 0,
    }
    candidate_usernames = set()
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip():
                continue
            if row.startswith('adduser#'):
                parts = row.split('#')
                if len(parts) < 2:
                    continue
                n = len(parts)
                role = (parts[-3].strip().lower() if n >= 17 else (parts[-2].strip().lower() if n >= 16 else (parts[-1].strip().lower() if n >= 15 else 'candidate')))
                username = parts[1]
                if role != 'recruiter':
                    role = 'recruiter' if username.lower().startswith('recruiter') else 'candidate'
                if role == 'candidate':
                    candidate_usernames.add(username)
                    analytics['total_candidates'] += 1
            elif row.startswith('job#'):
                parts = row.split('#')
                if len(parts) >= 2:
                    analytics['jobs_posted'] += 1
                    if recruiter_username and parts[1] == recruiter_username:
                        analytics['my_jobs_posted'] += 1
    except Exception:
        pass
    try:
        read_details('status')
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) < 2 or parts[1] not in candidate_usernames:
                continue
            if parts[0] == 'accepted':
                analytics['verified_candidates'] += 1
            elif parts[0] == 'declined':
                analytics['declined_candidates'] += 1
    except Exception:
        pass
    analytics['pending_candidates'] = max(
        0,
        analytics['total_candidates'] - analytics['verified_candidates'] - analytics['declined_candidates']
    )
    try:
        read_details('account')
        for row in details.split('\n'):
            if not row.strip():
                continue
            if row.startswith('interview#'):
                analytics['mock_interviews'] += 1
            elif not row.startswith('resume#'):
                parts = row.split('#')
                if len(parts) >= 5 and parts[0] in candidate_usernames:
                    analytics['certificates_uploaded'] += 1
    except Exception:
        pass
    if not recruiter_username:
        analytics['my_jobs_posted'] = analytics['jobs_posted']
    try:
        jobs, _ = get_recruiter_job_applications(recruiter_username)
        applications_received = [a for a in _load_applications() if a.get('recruiter') == recruiter_username]
        analytics['my_applications_count'] = len(applications_received)
        analytics['jobs_with_applications'] = len([j for j in jobs if j.get('applications_count', 0) > 0])
    except Exception:
        pass
    return analytics


def get_analytics_data():
    """Aggregate data for admin Analytics page: stats, verification breakdown, jobs, certificates, interviews."""
    stats = get_recruiter_stats()
    declined_count = 0
    certificates_count = 0
    interviews_count = 0
    job_by_role = {}
    occupation_counts = {}
    try:
        read_details('status')
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 1 and parts[0] == 'declined':
                declined_count += 1
    except Exception:
        pass
    try:
        read_details('account')
        for row in details.split('\n'):
            if not row.strip():
                continue
            if row.startswith('interview#'):
                interviews_count += 1
            elif not row.startswith('resume#'):
                parts = row.split('#')
                if len(parts) >= 5:
                    certificates_count += 1
    except Exception:
        pass
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 6 and parts[0] == 'job':
                role = parts[2] or 'Unspecified'
                job_by_role[role] = job_by_role.get(role, 0) + 1
            elif len(parts) >= 15 and parts[0] == 'adduser':
                user_role = (parts[14].strip().lower() if len(parts) > 14 else '')
                if user_role == 'candidate':
                    occ = (parts[5] or '').strip() or 'Other'
                    occupation_counts[occ] = occupation_counts.get(occ, 0) + 1
    except Exception:
        pass
    verification_labels = ['Verified', 'Pending', 'Declined']
    verification_values = [
        stats.get('verified_users', 0),
        stats.get('pending_kyc', 0),
        declined_count,
    ]
    job_roles = list(job_by_role.keys())[:10]
    job_counts = [job_by_role[r] for r in job_roles]
    occ_labels = list(occupation_counts.keys())[:8]
    occ_values = [occupation_counts[l] for l in occ_labels]
    return {
        'stats': stats,
        'declined_count': declined_count,
        'certificates_count': certificates_count,
        'interviews_count': interviews_count,
        'verification_labels': verification_labels,
        'verification_values': verification_values,
        'job_roles': job_roles,
        'job_counts': job_counts,
        'occupation_labels': occ_labels,
        'occupation_values': occ_values,
    }


def get_user_role_from_adduser(username):
    """Return 'recruiter', 'candidate', or None if not found in adduser."""
    if not username:
        return None
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip() or not row.startswith('adduser#'):
                continue
            parts = row.split('#')
            if len(parts) < 2 or parts[1] != username:
                continue
            n = len(parts)
            role = (parts[-3].strip().lower() if n >= 17 else (parts[-2].strip().lower() if n >= 16 else (parts[-1].strip().lower() if n >= 15 else 'candidate')))
            if role != 'recruiter':
                role = 'recruiter' if str(parts[1]).lower().startswith('recruiter') else 'candidate'
            return role
    except Exception:
        pass
    return None


def is_accepted_recruiter(username, password):
    """True if username/password are in status as accepted and the user has role=recruiter in adduser."""
    try:
        read_details('status')
        accepted = False
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 3 and parts[0] == 'accepted' and parts[1] == username and parts[2] == password:
                accepted = True
                break
        if not accepted:
            return False
    except Exception:
        return False
    return get_user_role_from_adduser(username) == 'recruiter'


def _is_accepted_in_status(username, password):
    """True if username/password appear in status contract as accepted."""
    try:
        read_details('status')
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 3 and parts[0] == 'accepted' and parts[1] == username and parts[2] == password:
                return True
    except Exception:
        pass
    return False


@app.route('/RecruiterLoginAction', methods=['POST'])
@app.route('/recruiter_login_action', methods=['POST'])
def RecruiterLoginAction():
    if request.method == 'POST':
        username = request.form.get('t1', '').strip()
        password = request.form.get('t2', '')
        if username in get_blocked_usernames():
            return render_template('recruiter/RecruiterLogin.html', data='Account is blocked. Contact admin.')
        if username in get_deleted_usernames():
            return render_template('recruiter/RecruiterLogin.html', data='Account removed. Contact admin.')
        if username and password and is_accepted_recruiter(username, password):
            token = _create_jwt(username, 'recruiter')
            context = "Welcome " + username
            analytics = get_recruiter_analytics(username)
            response = make_response(render_template('recruiter/RecruiterScreen.html', data=context, analytics=analytics, username=username))
            response.set_cookie(JWT_COOKIE_NAME, token, httponly=True, max_age=JWT_EXPIRY_HOURS * 3600, samesite='Lax')
            return response
        if username and password and _is_accepted_in_status(username, password) and get_user_role_from_adduser(username) == 'candidate':
            return render_template('recruiter/RecruiterLogin.html', data='This account is a candidate. Please use Candidate Login.')
        return render_template('recruiter/RecruiterLogin.html', data='Invalid recruiter details or account not verified.')

@app.route('/AdminLoginAction', methods=['POST'])
def AdminLoginAction():
    if request.method == 'POST':
        username = request.form['t1']
        password = request.form['t2']
        if username == 'admin' and password == 'admin':
            token = _create_jwt('admin', 'admin')
            context = "Welcome Admin"
            stats = get_recruiter_stats()
            recent_activities = get_recent_activities()
            response = make_response(render_template('admin/AdminDashboard.html', data=context, stats=stats, recent_activities=recent_activities))
            response.set_cookie(JWT_COOKIE_NAME, token, httponly=True, max_age=JWT_EXPIRY_HOURS * 3600, samesite='Lax')
            return response
        else:
            context = "Invalid Admin Details"
            return render_template('admin/AdminLogin.html', msg=context)

@app.route('/SignupAction', methods=['POST'])
def signup_action():
    global details
    if request.method == 'POST':
        username = request.form.get('t1', '')
        password = request.form.get('t2', '')
        fname = request.form.get('t3', '')
        lname = request.form.get('t4', '')
        occ = request.form.get('t5', '')
        inrange = request.form.get('t6', '')
        dob = request.form.get('t7', '')
        gen = request.form.get('t8', '')
        fadd = request.form.get('t9', '')
        pn1 = request.form.get('t10', '')
        pn2 = request.form.get('t11', '')
        email = request.form.get('t12', '')
        country = request.form.get('t13', '')
        role = request.form.get('role', 'candidate').lower()
        if role not in ('candidate', 'recruiter'):
            role = 'candidate'
        if role == 'recruiter':
            occ = request.form.get('t15', '') or occ  # company name for recruiters
        created_at = datetime.now().strftime('%Y-%m-%d %H:%M')
        experience_level = request.form.get('t14', '')  # Experience level for candidates (entry, junior, mid, etc.)
        record = 'none'
        read_details("adduser")
        rows = details.split("\n")
        for i in range(len(rows)-1):
            arr = rows[i].split("#")
            if arr[0] == "adduser":
                if arr[1] == username:
                    record = "exists"
                    break
        if record == 'none':
            data = "adduser#"+username+"#"+password+"#"+fname+"#"+lname+"#"+occ+"#"+inrange+"#"+dob+"#"+gen+"#"+fadd+"#"+pn1+"#"+pn2+"#"+email+"#"+country+"#"+role+"#"+created_at+"#"+experience_level+"\n"
            save_data_blockchain(data,"adduser")
            context='Registration request submitted for verification.'
            return render_template('candidate/Signup.html', msg=context)
        else:
            context=username+' Username already exists'
            return render_template('candidate/Signup.html', msg=context)  

def checkVerificationStatus(candidate_username):
    read_details('status')
    arr = details.split("\n")
    for i in range(len(arr)-1):
        array = arr[i].split("#")
        if len(array) >= 2 and array[1] == candidate_username:
            return True
    return False


def get_candidate_status_map():
    """Return dict username -> 'accepted'|'declined' from blockchain status."""
    status_map = {}
    try:
        read_details('status')
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 2 and parts[0] in ('accepted', 'declined'):
                status_map[parts[1]] = parts[0]
    except Exception:
        pass
    return status_map


def get_all_candidates_with_status():
    """Return list of candidate dicts (username, password, fname, lname, email, occ, status) for Manage Users. Excludes recruiter role."""
    status_map = get_candidate_status_map()
    candidates = []
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip() or not row.startswith('adduser#'):
                continue
            parts = row.split('#')
            if len(parts) < 14:
                continue
            n = len(parts)
            role = (parts[-2].strip().lower() if n >= 16 else (parts[-1].strip().lower() if n >= 15 else 'candidate'))
            if role != 'recruiter' and str(parts[1]).lower().startswith('recruiter'):
                role = 'recruiter'
            if role == 'recruiter':
                continue
            username, password = parts[1], parts[2]
            fname = parts[3]
            lname = parts[4]
            occ = parts[5]
            email = parts[12] if len(parts) > 12 else ''
            status = status_map.get(username, 'pending')
            candidates.append({
                'username': username,
                'password': password,
                'first_name': fname,
                'last_name': lname,
                'email': email,
                'occupation': occ,
                'status': status,
            })
    except Exception:
        pass
    return candidates


def get_pending_candidates_for_approve_all():
    """Return list of (username, password) for candidates who have no status yet."""
    status_map = get_candidate_status_map()
    pending = []
    try:
        read_details('adduser')
        for row in details.split('\n'):
            if not row.strip() or not row.startswith('adduser#'):
                continue
            parts = row.split('#')
            if len(parts) < 3:
                continue
            username, password = parts[1], parts[2]
            if username not in status_map:
                pending.append((username, password))
    except Exception:
        pass
    return pending

def get_all_recruiters_for_manage():
    """Return list of recruiter dicts (username, email, role, company, status) for Manage Users. Includes system admin + blockchain recruiters."""
    recruiters = [{'username': 'admin', 'email': '—', 'role': 'System Recruiter', 'company': '—', 'status': 'active'}]
    try:
        _, blockchain_recruiters = _build_pending_candidates_and_recruiters()
        for r in blockchain_recruiters:
            recruiters.append({
                'username': r.get('username', ''),
                'email': r.get('email') or '—',
                'role': 'Recruiter',
                'company': r.get('company_name') or '—',
                'status': r.get('status', 'pending'),
            })
    except Exception:
        pass
    return recruiters


@app.route('/Users', methods=['GET'])
def manage_users():
    """Admin: view all users (candidates and recruiters) in separate tabs. Excludes deleted."""
    deleted = get_deleted_usernames()
    blocked = get_blocked_usernames()
    all_candidates = get_all_candidates_with_status()
    candidates = [c for c in all_candidates if c['username'] not in deleted]
    recruiters = get_all_recruiters_for_manage()
    return render_template('admin/ManageUsers.html', candidates=candidates, recruiters=recruiters, blocked_usernames=blocked, msg=request.args.get('msg', ''))


@app.route('/admin/block_user/<username>', methods=['GET', 'POST'])
def admin_block_user(username):
    blocked = get_blocked_usernames()
    if username not in blocked:
        save_data_blockchain('blocked#%s\n' % username, 'account')
    return redirect(url_for('manage_users') + '?msg=User+blocked.')


@app.route('/admin/unblock_user/<username>', methods=['GET', 'POST'])
def admin_unblock_user(username):
    _account_remove_line('blocked', username)
    return redirect(url_for('manage_users') + '?msg=User+unblocked.')


@app.route('/admin/delete_user/<username>', methods=['GET', 'POST'])
def admin_delete_user(username):
    deleted = get_deleted_usernames()
    if username not in deleted:
        save_data_blockchain('deleted#%s\n' % username, 'account')
    return redirect(url_for('manage_users') + '?msg=User+removed+from+list.')


def _build_pending_candidates_and_recruiters():
    """Parse adduser rows and return (pending_candidates, pending_recruiters). Role and created_at from end of row (15th/16th)."""
    status_map = get_candidate_status_map()
    candidates = []
    recruiters = []
    try:
        read_details('adduser')
        for row in (details.split("\n") if details else []):
            if not row.strip() or not row.startswith('adduser#'):
                continue
            parts = row.split("#")
            n = len(parts)
            if n < 14:
                continue
           
            experience_level = parts[-1].strip() if n >= 17 else ''
            created_at = (parts[-2].strip() if n >= 17 else (parts[-1].strip() if n >= 16 else ''))
            role = (parts[-3].strip().lower() if n >= 17 else (parts[-2].strip().lower() if n >= 16 else (parts[-1].strip().lower() if n >= 15 else 'candidate')))
            if role != 'recruiter':
                role = 'recruiter' if str(parts[1]).lower().startswith('recruiter') else 'candidate'
            username = parts[1]
            password = parts[2]
            fname = parts[3]
            lname = parts[4]
            occ = parts[5]
            inrange = parts[6] if n > 6 else ''
            email = parts[12] if n > 12 else ''
            status = status_map.get(username, 'pending')
            EXP_LEVEL_LABELS = {'entry': 'Entry Level (0-2 years)', 'junior': 'Junior (2-5 years)', 'mid': 'Mid Level (5-10 years)', 'senior': 'Senior (10+ years)', 'lead': 'Lead/Manager'}
            exp_display = (EXP_LEVEL_LABELS.get(experience_level.lower(), experience_level) if experience_level else '') if role == 'candidate' else ''
            item = {
                'id': username,
                'username': username,
                'password': password,
                'first_name': fname,
                'last_name': lname,
                'email': email,
                'professional_title': occ,
                'experience_level': exp_display,
                'created_at': created_at,
                'status': status,
            }
            if role == 'recruiter':
                item['company_name'] = occ or 'N/A'
                item['job_title'] = inrange or 'N/A'
                recruiters.append(item)
            else:
                candidates.append(item)
    except Exception:
        pass
    return candidates, recruiters


@app.route('/admin/review_applications', methods=['GET'])
def admin_review_applications():
    """Redirect to CheckUser (pending verification requests)."""
    return redirect(url_for('viewPendingCandidates'))


@app.route('/CheckUser', methods=['GET', 'POST'])
def viewPendingCandidates():
    if request.method == 'GET':
        all_candidates, all_recruiters = _build_pending_candidates_and_recruiters()
        pending_candidates = [c for c in all_candidates if c.get('status') == 'pending']
        pending_recruiters = [r for r in all_recruiters if r.get('status') == 'pending']
        return render_template('admin/CheckUser.html',
            pending_candidates=pending_candidates,
            pending_recruiters=pending_recruiters,
            msg=request.args.get('msg', ''))

@app.route('/SubmitStatus', methods=['GET', 'POST'])
def submit_verification_status():
    if request.method == 'GET':
        username = request.args.get('username', '')
        password = request.args.get('password', '')
        return render_template('admin/SubmitStatus.html', username=username, password=password)

    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        status = request.form.get('t1', '')
        if not username or not password or status not in ('accepted', 'declined'):
            if request.form.get('ajax'):
                return jsonify({'success': False, 'message': 'Invalid request.'})
            return render_template('admin/SubmitStatus.html', username=username, password=password, msg='Invalid request.')
        data = status + "#" + username + "#" + password + "\n"
        save_data_blockchain(data, "status")
        context = "Verification complete. The user can now log in." if status == "accepted" else "Verification declined."
        if request.form.get('ajax'):
            return jsonify({'success': True, 'message': context, 'status': status})
        return render_template('admin/SubmitStatus.html', data=context, success=True)


@app.route('/', methods=['GET', 'POST'])
def home():
    if request.method == 'GET':
       return render_template('common/index.html', msg='')

@app.route('/Login', methods=['GET', 'POST'])
def Login():
    if request.method == 'GET':
       return render_template('candidate/Login.html', msg='')

@app.route('/AdminLogin', methods=['GET', 'POST'])
def AdminLogin():
    if request.method == 'GET':
       return render_template('admin/AdminLogin.html', msg='')

@app.route('/AdminDashboard', methods=['GET', 'POST'])
def AdminDashboard():
    if request.method == 'GET':
        stats = get_recruiter_stats()
        recent_activities = get_recent_activities()
        msg = request.args.get('msg', '')
        return render_template('admin/AdminDashboard.html', msg=msg, stats=stats, recent_activities=recent_activities)


@app.route('/Analytics', methods=['GET'])
def analytics_page():
    data = get_analytics_data()
    return render_template('admin/Analytics.html', **data)


@app.route('/RecruiterLogin', methods=['GET'])
def RecruiterLogin():
    return render_template('recruiter/RecruiterLogin.html', msg='')


@app.route('/RecruiterScreen', methods=['GET'])
def RecruiterScreen():
    username = _current_recruiter_username()
    if not username:
        return redirect(url_for('RecruiterLogin'))
    analytics = get_recruiter_analytics(username)
    return render_template('recruiter/RecruiterScreen.html', data='', analytics=analytics, username=username)

@app.route('/Signup', methods=['GET', 'POST'])
def Signup():
    if request.method == 'GET':
       return render_template('candidate/Signup.html', msg='')

@app.route('/UserScreen', methods=['GET', 'POST'])
def UserScreen():
    if request.method == 'GET':
        username = _current_candidate_username()
        if not username:
            return redirect(url_for('Login'))
        stats = get_candidate_analytics(username)
        return render_template('candidate/UserScreen.html', msg=request.args.get('msg', ''), username=username, stats=stats)

@app.route('/index', methods=['GET', 'POST'])
def index():
    if request.method == 'GET':
       return render_template('common/index.html', msg='')

@app.route('/SubmitStatusPage', methods=['GET'])
def submit_status_page():
    if request.method == 'GET':
       return render_template('admin/SubmitStatus.html', msg='')


@app.route('/AdminScreen', methods=['GET', 'POST'])
def admin_screen():
    if request.method == 'GET':
       stats = get_recruiter_stats()
       return render_template('admin/AdminScreen.html', data='', stats=stats)


@app.route('/ResumeUpload', methods=['GET', 'POST'])
def resume_upload():
    username = _current_candidate_username()
    if request.method == 'GET':
        return render_template('candidate/ResumeUpload.html', msg='')
    if request.method == 'POST':
        if not username:
            return render_template('candidate/ResumeUpload.html', msg='Please log in first.')
        if 'resume_file' not in request.files:
            return render_template('candidate/ResumeUpload.html', msg='No file selected.')
        f = request.files['resume_file']
        if not f.filename:
            return render_template('candidate/ResumeUpload.html', msg='No file selected.')
        fn = f.filename.lower()
        if not (fn.endswith('.pdf') or fn.endswith('.docx') or fn.endswith('.doc')):
            return render_template('candidate/ResumeUpload.html', msg='Please upload PDF or DOC/DOCX only.')
        content = f.read()
        try:
            from ml_services.resume_extractor import extract_resume_details, encode_resume_for_blockchain
            from ml_services.job_matcher import match_jobs
            from ml_services.career_insights import get_external_resources_for_skills
            extracted = extract_resume_details(content, f.filename)
            if extracted.get('error'):
                return render_template('candidate/ResumeUpload.html', msg=extracted['error'])
            payload = encode_resume_for_blockchain(extracted)
            save_resume_to_blockchain(username, payload)
        except Exception as e:
            return render_template('candidate/ResumeUpload.html', msg='Resume processing failed: %s' % str(e))
        read_details('adduser')
        jobs_raw = []
        for row in details.split('\n'):
            if not row.strip():
                continue
            parts = row.split('#')
            if len(parts) >= 6 and parts[0] == 'job':
                jobs_raw.append({'recruiter': parts[1], 'role': parts[2], 'skills': parts[3], 'experience': parts[4], 'location': parts[5]})
        try:
            matched = match_jobs(extracted, jobs_raw)
        except Exception:
            matched = [{'job': j, 'score': 0.5} for j in jobs_raw]
        skills = extracted.get('skills') or []
        external_resources = get_external_resources_for_skills(skills) if skills else []
        return render_template(
            'candidate/ResumeUpload.html',
            msg='Resume extracted and saved to blockchain. See matching jobs below.',
            extracted=extracted,
            matched_jobs=matched,
            external_resources=external_resources,
            file_hash=hashlib.sha256(content).hexdigest(),
        )


def _current_candidate_username():
    """Read logged-in candidate username from JWT cookie only."""
    payload = _get_jwt_payload()
    if payload and payload.get('role') == 'candidate':
        return payload.get('sub')
    return None


def _is_admin_logged_in():
    """True if request has valid JWT with role=admin and sub=admin."""
    payload = _get_jwt_payload()
    return payload and payload.get('role') == 'admin' and payload.get('sub') == 'admin'


@app.route('/CertificateUpload', methods=['GET', 'POST'])
def certificate_upload():
    user_id = _current_candidate_username()
    certificates = get_candidate_certificates(user_id) if user_id else []
    if request.method == 'GET':
        return render_template('candidate/CertificateUpload.html', msg='', certificates=certificates, username=user_id or '')
    if request.method == 'POST':
        if not user_id:
            return render_template('candidate/CertificateUpload.html', msg='Please log in first.', certificates=certificates, username='')
        if 'cert_file' in request.files:
            f = request.files['cert_file']
            cert_name = request.form.get('cert_name', f.filename or 'cert')
            if f.filename:
                content = f.read()
                file_hash = generate_certificate_hash(content)
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                data = user_id+"#"+cert_name+"#"+file_hash+"#"+timestamp+"#Stored\n"
                save_data_blockchain(data, "account")
                try:
                    ext = os.path.splitext(f.filename or cert_name or '')[-1] or '.bin'
                    safe_ext = ext.lower() if ext.lower() in ('.pdf', '.png', '.jpg', '.jpeg', '.webp') else '.bin'
                    cert_dir = os.path.join(CERTIFICATES_DIR, user_id)
                    os.makedirs(cert_dir, exist_ok=True)
                    cert_path = os.path.join(cert_dir, file_hash + safe_ext)
                    with open(cert_path, 'wb') as out:
                        out.write(content)
                except Exception:
                    pass
                certificates = get_candidate_certificates(user_id)
                return render_template('candidate/CertificateUpload.html', msg='Certificate hash stored on blockchain.', file_hash=file_hash, certificates=certificates, username=user_id)
        return render_template('candidate/CertificateUpload.html', msg='No file selected.', certificates=certificates, username=user_id)


def _find_certificate_file(username, file_hash):
    """Return path to stored certificate file if it exists, else None. Only allow alphanumeric hash."""
    if not username or not file_hash or not all(c in '0123456789abcdef' for c in (file_hash or '').lower()):
        return None
    cert_dir = os.path.join(CERTIFICATES_DIR, username)
    if not os.path.isdir(cert_dir):
        return None
    for name in os.listdir(cert_dir):
        if name.startswith(file_hash) and os.path.isfile(os.path.join(cert_dir, name)):
            return os.path.join(cert_dir, name)
    return None


@app.route('/certificate/file/<username>/<file_hash>', methods=['GET'])
def certificate_file(username, file_hash):
    """Serve stored certificate file; only the owning candidate can access."""
    if _current_candidate_username() != username:
        return redirect(url_for('Login'))
    path = _find_certificate_file(username, file_hash)
    if not path:
        return 'Certificate file not found.', 404
    return send_file(path, as_attachment=False, download_name=os.path.basename(path))


@app.route('/PostJob', methods=['GET', 'POST'])
@app.route('/post_job', methods=['GET', 'POST'])
def post_job():
    recruiter_username = _current_recruiter_username()
    if request.method == 'GET':
        return render_template('recruiter/PostJob.html', msg='', recruiter_id=(recruiter_username or 'admin'))
    if request.method == 'POST':
        role = request.form.get('t1', '')
        skills = request.form.get('t2', '')
        experience = request.form.get('t3', '')
        location = request.form.get('t4', '')
        recruiter_id = recruiter_username or request.form.get('t5', 'admin')
        data = "job#"+recruiter_id+"#"+role+"#"+skills+"#"+experience+"#"+location+"\n"
        save_data_blockchain(data, "adduser")
        return render_template('recruiter/PostJob.html', msg='Job posted successfully.', recruiter_id=recruiter_id)


@app.route('/ApplyJob', methods=['POST'])
def apply_job():
    username = _current_candidate_username()
    if not username:
        return redirect(url_for('Login'))
    if not get_candidate_resume(username):
        return redirect(url_for('job_recommendations') + '?msg=Upload+your+resume+first+before+applying.')
    recruiter = request.form.get('recruiter', '')
    role = request.form.get('role', '')
    skills = request.form.get('skills', '')
    experience = request.form.get('experience', '')
    location = request.form.get('location', '')
    job = {'recruiter': recruiter, 'role': role, 'skills': skills, 'experience': experience, 'location': location}
    job_key = _job_key(job)
    apps = _load_applications()
    if not any(a.get('candidate') == username and a.get('job_key') == job_key for a in apps):
        apps.append({
            'candidate': username,
            'recruiter': recruiter,
            'job_key': job_key,
            'role': role,
            'skills': skills,
            'experience': experience,
            'location': location,
            'status': 'applied',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        })
        _save_applications(apps)
    return redirect(url_for('job_recommendations') + '?msg=Application+submitted.')


@app.route('/RecruiterApplicationUpdate', methods=['POST'])
def recruiter_application_update():
    """Recruiter accepts or rejects an application."""
    recruiter = _current_recruiter_username()
    if not recruiter:
        return redirect(url_for('RecruiterLogin'))
    candidate = request.form.get('candidate', '')
    job_key = request.form.get('job_key', '')
    new_status = request.form.get('status', '')  # accepted | rejected
    if new_status not in ('accepted', 'rejected') or not candidate or not job_key:
        return redirect(url_for('recruiter_job_applications'))
    apps = _load_applications()
    for a in apps:
        if a.get('candidate') == candidate and a.get('job_key') == job_key and a.get('recruiter') == recruiter:
            a['status'] = new_status
            a['updated'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            break
    _save_applications(apps)
    return redirect(url_for('recruiter_job_applications') + '?msg=Application+%s.' % new_status)


@app.route('/JobRecommendations', methods=['GET'])
def job_recommendations():
    username = _current_candidate_username()
    if not username:
        return redirect(url_for('Login'))
    read_details('adduser')
    jobs_raw = []
    for row in details.split('\n'):
        if not row.strip():
            continue
        parts = row.split('#')
        if len(parts) >= 6 and parts[0] == 'job':
            jobs_raw.append({'recruiter': parts[1], 'role': parts[2], 'skills': parts[3], 'experience': parts[4], 'location': parts[5]})
    extracted = get_candidate_resume(username)
    matched_jobs = []
    external_resources = []
    if extracted:
        try:
            from ml_services.job_matcher import match_jobs
            from ml_services.career_insights import get_external_resources_for_skills
            matched_jobs = match_jobs(extracted, jobs_raw)
            skills = extracted.get('skills') or []
            external_resources = get_external_resources_for_skills(skills) if skills else []
        except Exception:
            matched_jobs = [{'job': j, 'score': 0.5} for j in jobs_raw]
    else:
        matched_jobs = [{'job': j, 'score': 0.5} for j in jobs_raw]
    app_map = get_candidate_applications_map(username)
    for m in matched_jobs:
        m['application_status'] = app_map.get(_job_key(m['job']))
    return render_template(
        'candidate/JobRecommendations.html',
        jobs=matched_jobs,
        username=username,
        extracted=extracted,
        has_resume=bool(extracted),
        external_resources=external_resources,
        msg=request.args.get('msg', ''),
    )


@app.route('/CareerInsights', methods=['GET'])
def career_insights():
    username = _current_candidate_username()
    if not username:
        return redirect(url_for('Login'))
    extracted = get_candidate_resume(username)
    skills = list(extracted.get('skills') or []) if extracted else []
    if not skills:
        target_role = get_occupation_from_adduser(username)
        skills = [target_role] if target_role else ['career development']
    has_resume = bool(extracted)
    try:
        from ml_services.career_insights import get_courses_for_skills, get_external_resources_for_skills
        courses = get_courses_for_skills(skills)
        external_resources = get_external_resources_for_skills(skills)
    except Exception:
        courses = []
        external_resources = []
    return render_template(
        'candidate/CareerInsights.html',
        username=username,
        skills=skills,
        courses=courses,
        external_resources=external_resources,
        has_resume=has_resume,
    )


@app.route('/HiringPrediction', methods=['GET'])
def hiring_prediction():
    username = _current_candidate_username()
    target_role = get_occupation_from_adduser(username)
    extracted = get_candidate_resume(username)
    probability = 0
    suggestions = []
    suggestion_items = []
    if extracted or target_role:
        try:
            from ml_services.job_matcher import hiring_probability_and_missing_skills
            from ml_services.career_insights import get_resources_for_suggestions
            probability, suggestions = hiring_probability_and_missing_skills(extracted, target_role)
            suggestion_items = get_resources_for_suggestions(suggestions)
        except Exception:
            pass
    return render_template(
        'candidate/HiringPrediction.html',
        username=username,
        target_role=target_role or 'Your target role',
        probability=probability,
        suggestions=suggestions,
        suggestion_items=suggestion_items,
    )


@app.route('/InterviewPrep', methods=['GET'])
def interview_prep():
    return render_template('candidate/InterviewPrep.html', msg='')


@app.route('/InterviewQuestions', methods=['GET'])
def interview_questions():
    try:
        from ml_services.interview_mcqs import get_skills_list, get_questions_for_skill, get_skill_name
        skills_list = get_skills_list()
    except Exception:
        skills_list = []
    skill_id = request.args.get('skill', '').strip()
    questions = []
    skill_name = ''
    if skill_id:
        try:
            questions = get_questions_for_skill(skill_id)
            skill_name = get_skill_name(skill_id)
        except Exception:
            pass
    result = request.args.get('result')
    score_msg = request.args.get('score_msg', '')
    feedback_title = request.args.get('feedback_title', '')
    feedback_message = request.args.get('feedback_message', '')
    feedback_tone = request.args.get('feedback_tone', '')
    return render_template(
        'candidate/InterviewQuestions.html',
        skills_list=skills_list,
        skill_id=skill_id,
        skill_name=skill_name,
        questions=questions,
        result=result,
        score_msg=score_msg,
        feedback_title=feedback_title,
        feedback_message=feedback_message,
        feedback_tone=feedback_tone,
        wrong_answers=[],
    )


@app.route('/InterviewQuestionsSubmit', methods=['POST'])
def interview_questions_submit():
    username = _current_candidate_username()
    if not username:
        return redirect(url_for('Login'))
    skill_id = request.form.get('skill_id', '')
    if not skill_id:
        return redirect(url_for('interview_questions'))
    wrong_answers = []
    try:
        from ml_services.interview_mcqs import get_questions_for_skill, score_answers, get_feedback_for_score, get_skill_name, get_wrong_answers_detail
        questions = get_questions_for_skill(skill_id)
        answers = []
        for i in range(len(questions)):
            val = request.form.get('q%d' % i, '-1')
            try:
                answers.append(int(val))
            except ValueError:
                answers.append(-1)
        correct, total, pct = score_answers(skill_id, answers)
        wrong_answers = get_wrong_answers_detail(skill_id, answers)
        feedback = get_feedback_for_score(pct)
        skill_name = get_skill_name(skill_id)
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        feedback_text = "MCQ %s %d/%d %d%%" % (skill_name, correct, total, pct)
        data = "interview#%s#%s#%s#%s#%s\n" % (username, str(pct), feedback_text.replace("#", "-"), timestamp, (skill_name or "").replace("#", "-"))
        try:
            save_data_blockchain(data, "account")
        except Exception:
            pass
    except Exception:
        correct, total, pct = 0, 0, 0
        feedback = {"title": "Error", "message": "Could not score the test.", "tone": "warning"}
    score_msg = "%d / %d (%d%%)" % (correct, total, pct)
    try:
        from ml_services.interview_mcqs import get_skills_list, get_skill_name
        skills_list = get_skills_list()
        skill_name = get_skill_name(skill_id)
    except Exception:
        skills_list = []
        skill_name = skill_id
    return render_template(
        'candidate/InterviewQuestions.html',
        skills_list=skills_list,
        skill_id=skill_id,
        skill_name=skill_name,
        questions=[],
        result='1',
        score_msg=score_msg,
        feedback_title=feedback.get("title", ""),
        feedback_message=feedback.get("message", ""),
        feedback_tone=feedback.get("tone", "info"),
        wrong_answers=wrong_answers,
    )


@app.route('/MockInterviewSubmit', methods=['POST'])
def mock_interview_submit():
    username = _current_candidate_username()
    if not username:
        return redirect(url_for('Login'))
    feedback = request.form.get('feedback', '')
    score = request.form.get('score', '0')
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    data = "interview#"+username+"#"+score+"#"+feedback+"#"+timestamp+"\n"
    save_data_blockchain(data, "account")
    stats = get_candidate_analytics(username)
    return render_template('candidate/UserScreen.html', msg='Interview feedback saved.', username=username, stats=stats)


@app.route('/VerifiedCandidates', methods=['GET'])
@app.route('/view_verified_candidates', methods=['GET'])
def view_verified_candidates():
    if not _current_recruiter_username():
        return redirect(url_for('RecruiterLogin'))
    deleted = get_deleted_usernames()
    verified = []
    for c in get_all_candidates_with_status():
        if c.get('status') == 'accepted' and c.get('username') not in deleted:
            verified.append(c)
    analytics = get_recruiter_analytics(_current_recruiter_username())
    return render_template('recruiter/VerifiedCandidates.html', candidates=verified, analytics=analytics)


@app.route('/view_pending_candidates', methods=['GET'])
def recruiter_pending_candidates():
    return redirect(url_for('viewPendingCandidates'))


@app.route('/JobApplications', methods=['GET'])
@app.route('/job_applications', methods=['GET'])
def recruiter_job_applications():
    username = _current_recruiter_username()
    if not username:
        return redirect(url_for('RecruiterLogin'))
    jobs, total_applications = get_recruiter_job_applications(username)
    analytics = get_recruiter_analytics(username)
    applications_received = [a for a in _load_applications() if a.get('recruiter') == username]
    return render_template(
        'recruiter/JobApplications.html',
        jobs=jobs,
        total_applications=total_applications,
        analytics=analytics,
        applications_received=applications_received,
        msg=request.args.get('msg', ''),
    )


@app.route('/RecruiterViewResume/<username>', methods=['GET'])
def recruiter_view_resume(username):
    """Recruiter-only: view a candidate's extracted resume (from blockchain)."""
    if not _current_recruiter_username():
        return redirect(url_for('RecruiterLogin'))
    resume = get_candidate_resume(username)
    return render_template('recruiter/ViewResume.html', candidate_username=username, resume=resume)


@app.route('/admin/approve_all', methods=['GET'])
def admin_approve_all():
    """Accept all pending verification requests at once."""
    pending = get_pending_candidates_for_approve_all()
    if not pending:
        stats = get_recruiter_stats()
        recent_activities = []
        return render_template('admin/AdminDashboard.html', msg='No pending requests to approve.', stats=stats, recent_activities=get_recent_activities())
    data = ''.join('accepted#%s#%s\n' % (u, p) for u, p in pending)
    try:
        save_data_blockchain(data, 'status')
        count = len(pending)
        return redirect(url_for('AdminDashboard') + '?msg=' + quote('All %d pending request(s) approved.' % count))
    except Exception as e:
        stats = get_recruiter_stats()
        recent_activities = []
        return render_template('admin/AdminDashboard.html', msg='Error approving: %s' % str(e), stats=stats, recent_activities=get_recent_activities())


@app.route('/Logout', methods=['GET', 'POST'])
def logout():
    global user_id
    user_id = None
    response = redirect(url_for('index'))
    response.delete_cookie(JWT_COOKIE_NAME)
    return response


if __name__ == '__main__':
    app.run(debug=True)  