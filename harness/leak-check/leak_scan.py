#!/usr/bin/env python3
import re, sys, os, stat, subprocess, unicodedata, zipfile, io, shutil

try:
    sys.stdout.reconfigure(errors='backslashreplace')
except Exception:
    pass

for _key in tuple(os.environ):
    if _key.startswith('GIT_TRACE') or _key in ('GIT_REDIRECT_STDOUT', 'GIT_REDIRECT_STDERR'):
        os.environ.pop(_key, None)
for _key in ('GIT_TRACE2', 'GIT_TRACE2_EVENT', 'GIT_TRACE2_PERF'):
    os.environ[_key] = '0'
os.environ['GIT_OPTIONAL_LOCKS'] = '0'
os.environ['GIT_NO_LAZY_FETCH'] = '1'
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
GIT = ['git', '-c', 'core.quotePath=false', '-c', 'core.fsmonitor=false',
       '-c', 'core.untrackedCache=false', '-c', 'gc.auto=0',
       '-c', 'maintenance.auto=false']


def git(*args, cwd=None):
    return subprocess.run(GIT + list(args), cwd=cwd, capture_output=True)


def git_text(*args):
    r = git(*args)
    return os.fsdecode(r.stdout).strip() if r.returncode == 0 else ''


def failure(reason, move):
    print(f'ERROR: {reason}')
    print(f'NEXT: {move}')


def enum_error(reason):
    failure('scan target enumeration failed',
            'run leak_scan.sh doctor in the target repository, repair the input or Git error, and rerun the scan')
    print(f'GATE: error (走査対象の列挙に失敗 ── {reason})')
    print('  空の列挙を「対象なし」と読むと検査せずに pass になる。repo 外での実行か git の故障を疑う')
    sys.exit(2)


def selected_git():
    for directory in os.environ.get('PATH', os.defpath).split(os.pathsep):
        found = shutil.which(os.path.join(directory or '.', 'git'))
        if not found:
            continue
        try:
            with open(found, 'rb') as handle:
                if b'agent-harness:git-guard-script' in handle.read(256):
                    continue
        except OSError:
            pass
        return found
    return ''


if sys.platform == 'darwin' and os.path.realpath(selected_git()) == '/usr/bin/git':
    selected = subprocess.run(['/usr/bin/xcode-select', '--print-path'], capture_output=True)
    if selected.returncode:
        enum_error('git toolchain を解決できない')
    binary = os.path.join(os.fsdecode(selected.stdout).strip(), 'usr/bin/git')
    if not os.path.isfile(binary) or not os.access(binary, os.X_OK):
        enum_error('git toolchain を読めない')
    GIT[0] = binary


args = sys.argv[1:]
mode = args[0] if args else '--auto'
fmt, src_pref, expect_n = 'records', 'worktree', ''
raw = b''
track = ['ls-files', '-s', '-z']
stage = ['diff', '--cached', '--raw', '-z', '--no-abbrev', '--diff-filter=ACMRT']
second = None
if mode in ('--tracked', '--staged', '--auto'):
    cmd = track if mode == '--tracked' else stage
    r = git(*cmd)
    if r.returncode:
        enum_error(f'git {"ls-files -s" if cmd is track else "diff --cached"} ({mode})')
    raw = r.stdout
    if mode == '--auto' and not raw:
        cmd = track
        r = git(*cmd)
        if r.returncode:
            enum_error('git ls-files -s (--auto)')
        raw = r.stdout
    src_pref = 'worktree' if cmd is track else 'object'
    second = ['ls-files', '-z'] if cmd is track else [
        'diff', '--cached', '--name-only', '-z', '--diff-filter=ACMRT']
    r = git(*second)
    if r.returncode == 0:
        expect_n = str(r.stdout.count(b'\0'))
elif mode in ('--records-from', '--files-from'):
    src_pref = 'object' if mode == '--records-from' else 'worktree'
    fmt = 'records' if mode == '--records-from' else 'names'
    path = args[1]
    try:
        with open(path, 'rb') as stream:
            raw = stream.read()
    except OSError:
        label = 'レコード file を読めない' if fmt == 'records' else 'path 一覧を読めない'
        enum_error(f'{label} ({mode} {path})')
else:
    fmt = 'names'
    raw = b''.join(os.fsencode(a) + b'\0' for a in args)

expect_n = os.environ.get('LEAK_SCAN_EXPECT_N') or expect_n
if not raw:
    if expect_n and expect_n != '0':
        failure('scan target counts disagree', 'repair target enumeration and rerun the same scan; zero hits are not clearance')
        print(f'[SCAN-SET] 列挙 0 件 / 第二経路 {expect_n} 件 ── 照合 NG')
        print(f'GATE: error (走査集合の照合が合わない ── 列挙 0 件に対し第二経路が {expect_n} 件。列挙側の故障で、hit 0 件は clean の意味ではない)')
        sys.exit(2)
    print('[SCAN-SET] 列挙 0 件 / 本文走査 0 ── 走査対象なし')
    print('GATE: pass (走査対象ファイルなし)')
    sys.exit(0)

here = os.path.dirname(os.path.abspath(__file__))
deny_path = os.path.join(here, '.leak-denylist')
gitcommon = git_text('rev-parse', '--git-common-dir')
gitdir = git_text('rev-parse', '--git-dir')
gitcommon = os.path.realpath(gitcommon) if gitcommon and os.path.isdir(gitcommon) else ''
gitdir = os.path.realpath(gitdir) if gitdir and os.path.isdir(gitdir) else ''
linked_worktree = bool(gitdir and gitcommon and gitdir != gitcommon)
top = git_text('rev-parse', '--show-toplevel')


def declaration(base, name):
    path = os.path.join(base, name) if base else ''
    return path if path and os.path.isfile(path) else ''


deny_common_path = declaration(gitcommon, 'leak-denylist')
exempt_common_path = declaration(gitcommon, 'leak-denyexempt')
deny_repo_path = declaration(top, '.leak-denylist')
deny_exempt_path = declaration(top, '.leak-denyexempt')
for name, path, label in (('.leak-denylist', deny_repo_path, 'repo denylist'),
                          ('.leak-denyexempt', deny_exempt_path, 'denyexempt')):
    if path and git('-C', top, 'ls-files', '--error-unmatch', name).returncode == 0:
        detail = '.leak-denylist は語そのものが PII' if name == '.leak-denylist' else '語そのものが PII'
        failure(f'{name} is tracked', f'git rm --cached {name}, add {name} to .gitignore, and rerun the scan')
        print(f'GATE: error ({label} が tracked ── {detail})')
        print(f'  git rm --cached {name} && echo {name} >> .gitignore')
        sys.exit(2)
allow_repo_path = declaration(top, '.leak-allowhome')
dataok_path = declaration(top, '.leak-dataok')
operational_errors = []

LSFILES = re.compile(rb'^([0-7]{6}) ([0-9a-f]{40,}) [0-3]\t(.*)$', re.S)
LSTREE = re.compile(rb'^([0-7]{6}) (?:blob|tree|commit) ([0-9a-f]{40,})\t(.*)$', re.S)
ALLZERO = re.compile(rb'^0+$')

def parse_records(raw, fmt):
    fields = raw.split(b'\0') if b'\0' in raw else raw.split(b'\n')
    recs, i = [], 0
    while i < len(fields):
        fl = fields[i]
        i += 1
        if fmt == 'names':
            fl = fl.rstrip(b'\r')
        if not fl.strip():
            continue
        if fmt == 'names':
            recs.append((fl, None, None))
            continue
        if fl.startswith(b':'):
            p = fl[1:].split(b' ')
            if len(p) < 5:
                continue
            npath = 2 if p[4][:1] in (b'R', b'C') else 1
            paths = fields[i:i + npath]
            i += npath
            if paths and paths[-1]:
                recs.append((paths[-1], p[1], p[3]))
            continue
        m = LSFILES.match(fl) or LSTREE.match(fl)
        if m:
            recs.append((m.group(3), m.group(1), m.group(2)))
        else:
            recs.append((fl, None, None))
        continue
    return recs

records, _seen = [], set()
for _p, _m, _o in parse_records(raw, fmt):
    f = os.fsdecode(_p)
    oid = None if (_o is None or ALLZERO.match(_o)) else _o.decode('ascii')
    fmode = _m.decode('ascii') if _m else ''
    key = (f, oid) if src_pref == 'object' else f
    if key in _seen:
        continue
    _seen.add(key)
    records.append((f, fmode, oid))

if expect_n != '':
    try:
        _expect = int(expect_n)
    except ValueError:
        _expect = None
    if _expect is not None and _expect != len(records):
        failure('scan target counts disagree', 'repair target enumeration and rerun the same scan; zero hits are not clearance')
        print(f'[SCAN-SET] 列挙 {len(records)} 件 / 第二経路 {_expect} 件 ── 照合 NG')
        print(f'GATE: error (走査集合の照合が合わない ── 列挙 {len(records)} 件に対し第二経路が {_expect} 件。'
              '列挙側の故障で、hit 0 件は clean の意味ではない)')
        sys.exit(2)

SNIFF_N = 2048
CHUNK = 65536
BINARY = object()

def utf16_encoding(head):
    h = head[:SNIFF_N]
    if h.startswith(b'\xff\xfe'):
        return 'utf-16-le'
    if h.startswith(b'\xfe\xff'):
        return 'utf-16-be'
    if len(h) < 4 or b'\x00' not in h:
        return None
    odd, even = h[1::2].count(0), h[0::2].count(0)
    if odd >= 4 and odd >= 8 * even:
        return 'utf-16-le'
    if even >= 4 and even >= 8 * odd:
        return 'utf-16-be'
    return None

def is_binary_head(head):
    return b'\x00' in head[:SNIFF_N] and utf16_encoding(head) is None

def decode_text(data):
    enc = utf16_encoding(data[:SNIFF_N])
    if enc:
        body = data[2:] if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode('utf-8', errors='replace')

class Blobs:
    def __init__(self):
        self.p, self.dead = None, False

    def _proc(self):
        if self.p is None and not self.dead:
            try:
                self.p = subprocess.Popen(
                    GIT + ['cat-file', '--batch'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            except Exception:
                self.dead = True
        return self.p

    def _kill(self):
        self.dead = True
        p, self.p = self.p, None
        if p is not None:
            try:
                p.stdin.close()
                p.stdout.close()
                p.wait(timeout=5)
            except Exception:
                pass

    def read(self, oid, sniff=False):
        p = self._proc()
        if p is None:
            return None
        try:
            p.stdin.write((oid + '\n').encode('ascii'))
            p.stdin.flush()
            hdr = p.stdout.readline().split()
            if len(hdr) == 2 and hdr[1] in (b'missing', b'ambiguous'):
                return None
            if len(hdr) < 3 or not hdr[2].isdigit():
                self._kill()
                return None
            n = int(hdr[2])
            drop = hdr[1] != b'blob'
            got, out, binary = 0, [], False
            while got < n:
                chunk = p.stdout.read(min(CHUNK, n - got))
                if not chunk:
                    self._kill()
                    return None
                got += len(chunk)
                if drop or binary:
                    continue
                out.append(chunk)
                if sniff and len(out) == 1 and is_binary_head(chunk):
                    binary, out = True, []
            p.stdout.read(1)
            if drop:
                return None
            return BINARY if binary else b''.join(out)
        except Exception:
            self._kill()
            return None

    def close(self):
        if self.p is not None:
            try:
                self.p.stdin.close()
                self.p.wait(timeout=5)
            except Exception:
                pass

blobs = Blobs()

def read_worktree(f, sniff=False):
    try:
        with open(f, 'rb') as fh:
            head = fh.read(SNIFF_N)
            if sniff and is_binary_head(head):
                return BINARY, None
            if len(head) < SNIFF_N:
                return head, None
            return head + fh.read(), None
    except FileNotFoundError:
        return None, 'disk に無い'
    except IsADirectoryError:
        return None, 'ディレクトリ'
    except Exception:
        return None, '読取不能'

def get_content(f, oid, prefer, sniff=False):
    if prefer == 'object' and oid:
        data = blobs.read(oid, sniff)
        if data is None:
            operational_errors.append(f'{f}: blob 読取不能 ({oid})')
        if data is not None:
            return data, 'object', None
        data, why = read_worktree(f, sniff)
        if data is not None:
            return data, 'worktree', 'object-fallback'
        return None, None, f'blob 読取不能 / {why}'
    data, why = read_worktree(f, sniff)
    if data is not None:
        return data, 'worktree', None
    if oid:
        blob = blobs.read(oid, sniff)
        if blob is None:
            operational_errors.append(f'{f}: blob 読取不能 ({oid})')
        if blob is not None:
            return blob, 'object', f'worktree-fallback:{why}'
    return None, None, why

def _deny_norm(s):
    return unicodedata.normalize('NFC', s)

def _deny_fold(s):
    return _deny_norm(s).casefold()

deny_terms = []
bad_patterns = []

exempt_terms = {}
bad_exempt = []
for _ep in (exempt_common_path, deny_exempt_path):
  if _ep and os.path.exists(_ep):
    for ln in open(_ep, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if not t or t.startswith('#'):
            continue
        if t.startswith('re:'):
            bad_exempt.append('re: 行は受けない(外すのは逐語の1語ずつ)')
            continue
        exempt_terms[_deny_fold(t)] = 0

def load_denylist(path, scope):
    if not path or not os.path.exists(path):
        return
    for ln in open(path, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if not t or t.startswith('#'):
            continue
        if scope == 'global' and _deny_fold(t) in exempt_terms:
            exempt_terms[_deny_fold(t)] += 1
            continue
        if t.startswith('re:'):
            pat = _deny_norm(t[3:].strip())
            if not pat:
                continue
            try:
                rx = re.compile(pat)
            except re.error as e:
                bad_patterns.append(f'{scope}: re: 行がコンパイルできない ({e})')
                continue
            deny_terms.append((scope, len(pat), False, rx.search))
        else:
            needle = _deny_fold(t)
            deny_terms.append((scope, len(t), True, lambda folded, n=needle: n in folded))

load_denylist(deny_path, 'global')
load_denylist(deny_common_path, 'repo')
load_denylist(deny_repo_path, 'repo')

def deny_hits(line):
    folded = None
    for scope, tlen, needs_fold, hit in deny_terms:
        if needs_fold:
            if folded is None:
                folded = _deny_fold(line)
            if hit(folded):
                yield scope, tlen
        elif hit(line):
            yield scope, tlen

if bad_patterns:
    failure('invalid denylist pattern', 'repair the reported denylist regular expression and rerun the scan')
    print('GATE: error (denylist の pattern が不正 ── 張ったつもりの網が無効になる)')
    for b in bad_patterns:
        print('  ' + b)
    sys.exit(2)

if bad_exempt:
    failure('invalid deny exemption', 'replace the reported exemption with a literal global term and rerun the scan')
    print('GATE: error (.leak-denyexempt の項目が不正 ── 検出器を無効化しかねない)')
    for b in bad_exempt:
        print('  ' + b)
    sys.exit(2)

ALLOW_HOME_SHAPE = re.compile(r'^(?:/Users/|/home/|[A-Za-z]:\\Users\\)[A-Za-z0-9._-]{2,}$')


def load_allowhome(path):
    homes, bad = {}, []
    if not path or not os.path.exists(path):
        return homes, bad
    own = os.path.expanduser('~').rstrip('/\\')
    with open(path, encoding='utf-8', errors='replace') as fh:
        for raw in fh:
            entry = raw.split('#', 1)[0].strip().rstrip('/\\')
            if not entry:
                continue
            if not ALLOW_HOME_SHAPE.match(entry):
                bad.append((entry, 'ホーム根 + 名前1つ の形でない'))
            elif entry.lower() == own.lower():
                bad.append((entry, '走査しているこの機械自身のホーム'))
            else:
                homes[entry] = 0
    return homes, bad


allow_homes, bad_allow = load_allowhome(allow_repo_path)
if bad_allow:
    failure('invalid home declaration', 'repair .leak-allowhome using the reported constraints and rerun the scan')
    print('GATE: error (.leak-allowhome の項目が不正 ── 検出器を無効化しかねない)')
    for entry, why in bad_allow:
        print(f'  {entry}  ── {why}')
    sys.exit(2)

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?')
EMAIL_LETTERS = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
TLDS = frozenset("""
AAA AARP ABB ABBOTT ABBVIE ABC ABLE ABOGADO ABUDHABI AC ACADEMY ACCENTURE ACCOUNTANT ACCOUNTANTS
ACO ACTOR AD ADS ADULT AE AEG AERO AETNA AF AFL AFRICA AG AGAKHAN AGENCY AI AIG AIRBUS AIRFORCE
AIRTEL AKDN AL ALIBABA ALIPAY ALLFINANZ ALLSTATE ALLY ALSACE ALSTOM AM AMAZON AMERICANEXPRESS
AMERICANFAMILY AMEX AMFAM AMICA AMSTERDAM ANALYTICS ANDROID ANQUAN ANZ AO AOL APARTMENTS APP APPLE
AQ AQUARELLE AR ARAB ARAMCO ARCHI ARMY ARPA ART ARTE AS ASDA ASIA ASSOCIATES AT ATHLETA ATTORNEY AU
AUCTION AUDI AUDIBLE AUDIO AUSPOST AUTHOR AUTO AUTOS AW AWS AX AXA AZ AZURE BA BABY BAIDU BANAMEX
BAND BANK BAR BARCELONA BARCLAYCARD BARCLAYS BAREFOOT BARGAINS BASEBALL BASKETBALL BAUHAUS BAYERN
BB BBC BBT BBVA BCG BCN BD BE BEATS BEAUTY BEER BERLIN BEST BESTBUY BET BF BG BH BHARTI BI BIBLE
BID BIKE BING BINGO BIO BIZ BJ BLACK BLACKFRIDAY BLOCKBUSTER BLOG BLOOMBERG BLUE BM BMS BMW BN
BNPPARIBAS BO BOATS BOEHRINGER BOFA BOM BOND BOO BOOK BOOKING BOSCH BOSTIK BOSTON BOT BOUTIQUE BOX
BR BRADESCO BRIDGESTONE BROADWAY BROKER BROTHER BRUSSELS BS BT BUILD BUILDERS BUSINESS BUY BUZZ BV
BW BY BZ BZH CA CAB CAFE CAL CALL CALVINKLEIN CAM CAMERA CAMP CANON CAPETOWN CAPITAL CAPITALONE CAR
CARAVAN CARDS CARE CAREER CAREERS CARS CASA CASE CASH CASINO CAT CATERING CATHOLIC CBA CBN CBRE CC
CD CENTER CEO CERN CF CFA CFD CG CH CHANEL CHANNEL CHARITY CHASE CHAT CHEAP CHINTAI CHRISTMAS
CHROME CHURCH CI CIPRIANI CIRCLE CISCO CITADEL CITI CITIC CITY CK CL CLAIMS CLEANING CLICK CLINIC
CLINIQUE CLOTHING CLOUD CLUB CLUBMED CM CN CO COACH CODES COFFEE COLLEGE COLOGNE COM COMMBANK
COMMUNITY COMPANY COMPARE COMPUTER COMSEC CONDOS CONSTRUCTION CONSULTING CONTACT CONTRACTORS
COOKING COOL COOP CORSICA COUNTRY COUPON COUPONS COURSES CPA CR CREDIT CREDITCARD CREDITUNION
CRICKET CROWN CRS CRUISE CRUISES CU CUISINELLA CV CW CX CY CYMRU CYOU CZ DAD DANCE DATA DATE DATING
DATSUN DAY DCLK DDS DE DEAL DEALER DEALS DEGREE DELIVERY DELL DELOITTE DELTA DEMOCRAT DENTAL
DENTIST DESI DESIGN DEV DHL DIAMONDS DIET DIGITAL DIRECT DIRECTORY DISCOUNT DISCOVER DISH DIY DJ DK
DM DNP DO DOCS DOCTOR DOG DOMAINS DOT DOWNLOAD DRIVE DTV DUBAI DUPONT DURBAN DVAG DVR DZ EARTH EAT
EC ECO EDEKA EDU EDUCATION EE EG EMAIL EMERCK ENERGY ENGINEER ENGINEERING ENTERPRISES EPSON
EQUIPMENT ER ERICSSON ERNI ES ESQ ESTATE ET EU EUROVISION EUS EVENTS EXCHANGE EXPERT EXPOSED
EXPRESS EXTRASPACE FAGE FAIL FAIRWINDS FAITH FAMILY FAN FANS FARM FARMERS FASHION FAST FEDEX
FEEDBACK FERRARI FERRERO FI FIDELITY FIDO FILM FINAL FINANCE FINANCIAL FIRE FIRESTONE FIRMDALE FISH
FISHING FIT FITNESS FJ FK FLICKR FLIGHTS FLIR FLORIST FLOWERS FLY FM FO FOO FOOD FOOTBALL FORD
FOREX FORSALE FORUM FOUNDATION FOX FR FREE FRESENIUS FRL FROGANS FRONTIER FTR FUJITSU FUN FUND
FURNITURE FUTBOL FYI GA GAL GALLERY GALLO GALLUP GAME GAMES GAP GARDEN GAY GB GBIZ GD GDN GE GEA
GENT GENTING GEORGE GF GG GGEE GH GI GIFT GIFTS GIVES GIVING GL GLASS GLE GLOBAL GLOBO GM GMAIL
GMBH GMO GMX GN GODADDY GOLD GOLDPOINT GOLF GOODYEAR GOOG GOOGLE GOP GOT GOV GP GQ GR GRAINGER
GRAPHICS GRATIS GREEN GRIPE GROCERY GROUP GS GT GU GUCCI GUGE GUIDE GUITARS GURU GW GY HAIR HAMBURG
HANGOUT HAUS HBO HDFC HDFCBANK HEALTH HEALTHCARE HELP HERE HERMES HIPHOP HISAMITSU HITACHI HIV HK
HKT HM HN HOCKEY HOLDINGS HOLIDAY HOMEDEPOT HOMEGOODS HOMES HOMESENSE HONDA HORSE HOSPITAL HOST
HOSTING HOT HOTELS HOTMAIL HOUSE HOW HR HSBC HT HU HUGHES HYATT HYUNDAI IBM ICBC ICE ICU ID IE IEEE
IFM IKANO IL IM IMAMAT IMDB IMMO IMMOBILIEN IN INC INDUSTRIES INFINITI INFO ING INK INSTITUTE
INSURANCE INSURE INT INTERNATIONAL INTUIT INVESTMENTS IO IPIRANGA IQ IR IRISH IS ISMAILI IST
ISTANBUL IT ITAU ITV JAGUAR JAVA JCB JE JEEP JETZT JEWELRY JIO JLL JM JMP JNJ JO JOBS JOBURG JOT
JOY JP JPMORGAN JPRS JUEGOS KAUFEN KDDI KE KERRYHOTELS KERRYPROPERTIES KFH KG KH KI KIA KIDS KIM
KINDLE KITCHEN KIWI KM KN KOELN KOMATSU KOSHER KP KPMG KPN KR KRD KRED KUOKGROUP KW KY KYOTO KZ LA
LACAIXA LAMBORGHINI LAMER LAND LANDROVER LANXESS LASALLE LAT LATINO LATROBE LAW LAWYER LB LC LDS
LEASE LECLERC LEFRAK LEGAL LEGO LEXUS LGBT LI LIDL LIFE LIFEINSURANCE LIFESTYLE LIGHTING LIKE LILLY
LIMITED LIMO LINCOLN LINK LIVE LIVING LK LLC LLP LOAN LOANS LOCKER LOCUS LOL LONDON LOTTE LOTTO
LOVE LPL LPLFINANCIAL LR LS LT LTD LTDA LU LUNDBECK LUXE LUXURY LV LY MA MADRID MAIF MAISON MAKEUP
MAN MANAGEMENT MANGO MAP MARKET MARKETING MARKETS MARRIOTT MARSHALLS MATTEL MBA MC MCKINSEY MD ME
MED MEDIA MEET MELBOURNE MEME MEMORIAL MEN MENU MERCK MERCKMSD MG MH MIAMI MICROSOFT MIL MINI MINT
MIT MITSUBISHI MK ML MLB MLS MM MMA MN MO MOBI MOBILE MODA MOE MOI MOM MONASH MONEY MONSTER MORMON
MORTGAGE MOSCOW MOTO MOTORCYCLES MOV MOVIE MP MQ MR MS MSD MT MTN MTR MU MUSEUM MUSIC MV MW MX MY
MZ NA NAB NAGOYA NAME NAVY NBA NC NE NEC NET NETBANK NETFLIX NETWORK NEUSTAR NEW NEWS NEXT
NEXTDIRECT NEXUS NF NFL NG NGO NHK NI NICO NIKE NIKON NINJA NISSAN NISSAY NL NO NOKIA NORTON NOW
NOWRUZ NOWTV NP NR NRA NRW NTT NU NYC NZ OBI OBSERVER OFFICE OKINAWA OLAYAN OLAYANGROUP OLLO OM
OMEGA ONE ONG ONL ONLINE OOO OPEN ORACLE ORANGE ORG ORGANIC ORIGINS OSAKA OTSUKA OTT OVH PA PAGE
PANASONIC PARIS PARS PARTNERS PARTS PARTY PAY PCCW PE PET PF PFIZER PG PH PHARMACY PHD PHILIPS
PHONE PHOTO PHOTOGRAPHY PHOTOS PHYSIO PICS PICTET PICTURES PID PIN PING PINK PIONEER PIZZA PK PL
PLACE PLAY PLAYSTATION PLUMBING PLUS PM PN PNC POHL POKER POLITIE PORN POST PR PRAXI PRESS PRIME
PRO PROD PRODUCTIONS PROF PROGRESSIVE PROMO PROPERTIES PROPERTY PROTECTION PRU PRUDENTIAL PS PT PUB
PW PWC PY QA QPON QUEBEC QUEST RACING RADIO RE READ REALESTATE REALTOR REALTY RECIPES RED
REDUMBRELLA REHAB REISE REISEN REIT RELIANCE REN RENT RENTALS REPAIR REPORT REPUBLICAN REST
RESTAURANT REVIEW REVIEWS REXROTH RICH RICHARDLI RICOH RIL RIO RIP RO ROCKS RODEO ROGERS ROOM RS
RSVP RU RUGBY RUHR RUN RW RWE RYUKYU SA SAARLAND SAFE SAFETY SAKURA SALE SALON SAMSCLUB SAMSUNG
SANDVIK SANDVIKCOROMANT SANOFI SAP SARL SAS SAVE SAXO SB SBI SBS SC SCB SCHAEFFLER SCHMIDT
SCHOLARSHIPS SCHOOL SCHULE SCHWARZ SCIENCE SCOT SD SE SEARCH SEAT SECURE SECURITY SEEK SELECT SENER
SERVICES SEVEN SEW SEX SEXY SFR SG SH SHANGRILA SHARP SHELL SHIA SHIKSHA SHOES SHOP SHOPPING SHOUJI
SHOW SI SILK SINA SINGLES SITE SJ SK SKI SKIN SKY SKYPE SL SLING SM SMART SMILE SN SNCF SO SOCCER
SOCIAL SOFTBANK SOFTWARE SOHU SOLAR SOLUTIONS SONG SONY SOY SPA SPACE SPORT SPOT SR SRL SS ST STADA
STAPLES STAR STATEBANK STATEFARM STC STCGROUP STOCKHOLM STORAGE STORE STREAM STUDIO STUDY STYLE SU
SUCKS SUPPLIES SUPPLY SUPPORT SURF SURGERY SUZUKI SV SWATCH SWISS SX SY SYDNEY SYSTEMS SZ TAB
TAIPEI TALK TAOBAO TARGET TATAMOTORS TATAR TATTOO TAX TAXI TC TCI TD TDK TEAM TECH TECHNOLOGY TEL
TEMASEK TENNIS TEVA TF TG TH THD THEATER THEATRE TIAA TICKETS TIENDA TIPS TIRES TIROL TJ TJMAXX TJX
TK TKMAXX TL TM TMALL TN TO TODAY TOKYO TOOLS TOP TORAY TOSHIBA TOTAL TOURS TOWN TOYOTA TOYS TR
TRADE TRADING TRAINING TRAVEL TRAVELERS TRAVELERSINSURANCE TRUST TRV TT TUBE TUI TUNES TUSHU TV TVS
TW TZ UA UBANK UBS UG UK UNICOM UNIVERSITY UNO UOL UPS US UY UZ VA VACATIONS VANA VANGUARD VC VE
VEGAS VENTURES VERISIGN VERSICHERUNG VET VG VI VIAJES VIDEO VIG VIKING VILLAS VIN VIP VIRGIN VISA
VISION VIVA VIVO VLAANDEREN VN VODKA VOLVO VOTE VOTING VOTO VOYAGE VU WALES WALMART WALTER WANG
WANGGOU WATCH WATCHES WEATHER WEATHERCHANNEL WEB WEBCAM WEBER WEBSITE WED WEDDING WEIBO WEIR WF
WHOSWHO WIEN WIKI WILLIAMHILL WIN WINDOWS WINE WINNERS WME WOODSIDE WORK WORKS WORLD WOW WS WTC WTF
XBOX XEROX XIN XN--11B4C3D XN--1CK2E1B XN--1QQW23A XN--2SCRJ9C XN--30RR7Y XN--3BST00M XN--3DS443G
XN--3E0B707E XN--3HCRJ9C XN--3PXU8K XN--42C2D9A XN--45BR5CYL XN--45BRJ9C XN--45Q11C XN--4DBRK0CE
XN--4GBRIM XN--54B7FTA0CC XN--55QW42G XN--55QX5D XN--5SU34J936BGSG XN--5TZM5G XN--6FRZ82G
XN--6QQ986B3XL XN--80ADXHKS XN--80AO21A XN--80AQECDR1A XN--80ASEHDB XN--80ASWG XN--8Y0A063A
XN--90A3AC XN--90AE XN--90AIS XN--9DBQ2A XN--9ET52U XN--9KRT00A XN--B4W605FERD XN--BCK1B9A5DRE4C
XN--C1AVG XN--C2BR7G XN--CCK2B3B XN--CCKWCXETD XN--CG4BKI XN--CLCHC0EA0B2G2A9GCD XN--CZR694B
XN--CZRS0T XN--CZRU2D XN--D1ACJ3B XN--D1ALF XN--E1A4C XN--ECKVDTC9D XN--EFVY88H XN--FCT429K
XN--FHBEI XN--FIQ228C5HS XN--FIQ64B XN--FIQS8S XN--FIQZ9S XN--FJQ720A XN--FLW351E XN--FPCRJ9C3D
XN--FZC2C9E2C XN--FZYS8D69UVGM XN--G2XX48C XN--GCKR3F0F XN--GECRJ9C XN--GK3AT1E XN--H2BREG3EVE
XN--H2BRJ9C XN--H2BRJ9C8C XN--HXT814E XN--I1B6B1A6A2E XN--IMR513N XN--IO0A7I XN--J1AEF XN--J1AMH
XN--J6W193G XN--JLQ480N2RG XN--JVR189M XN--KCRX77D1X4A XN--KPRW13D XN--KPRY57D XN--KPUT3I XN--L1ACC
XN--LGBBAT1AD8J XN--MGB9AWBF XN--MGBA3A3EJT XN--MGBA3A4F16A XN--MGBA7C0BBN0A XN--MGBAAM7A8H
XN--MGBAB2BD XN--MGBAH1A3HJKRD XN--MGBAI9AZGQP6J XN--MGBAYH7GPA XN--MGBBH1A XN--MGBBH1A71E
XN--MGBC0A9AZCG XN--MGBCA7DZDO XN--MGBCPQ6GPA1A XN--MGBERP4A5D4AR XN--MGBGU82A XN--MGBI4ECEXP
XN--MGBPL2FH XN--MGBT3DHD XN--MGBTX2B XN--MGBX4CD0AB XN--MIX891F XN--MK1BU44C XN--MXTQ1M
XN--NGBC5AZD XN--NGBE9E0A XN--NGBRX XN--NODE XN--NQV7F XN--NQV7FS00EMA XN--NYQY26A XN--O3CW4H
XN--OGBPF8FL XN--OTU796D XN--P1ACF XN--P1AI XN--PGBS0DH XN--PSSY2U XN--Q7CE6A XN--Q9JYB4C
XN--QCKA1PMC XN--QXA6A XN--QXAM XN--RHQV96G XN--ROVU88B XN--RVC1E0AM3E XN--S9BRJ9C XN--SES554G
XN--T60B56A XN--TCKWE XN--TIQ49XQYJ XN--UNUP4Y XN--VERMGENSBERATER-CTB XN--VERMGENSBERATUNG-PWB
XN--VHQUV XN--VUQ861B XN--W4R85EL8FHU5DNRA XN--W4RS40L XN--WGBH1C XN--WGBL6A XN--XHQ521B
XN--XKC2AL3HYE2A XN--XKC2DL3A5EE0H XN--Y9A3AQ XN--YFRO4I67O XN--YGBI2AMMX XN--ZFR164B XXX XYZ
YACHTS YAHOO YAMAXUN YANDEX YE YODOBASHI YOGA YOKOHAMA YOU YOUTUBE YT YUN ZA ZAPPOS ZARA ZERO ZIP
ZM ZONE ZUERICH ZW
""".lower().split())
EMAIL_OK = ('users.noreply.github.com', 'example.com', 'example.org', 'example.net')
EMAIL_OK_TLD = ('invalid', 'test', 'example', 'localhost')

def _email_is_address(e):
    for label in e.rpartition('@')[2].lower().split('.')[1:]:
        if label in TLDS or any(c in '-0123456789' and label[:i] in TLDS
                                for i, c in enumerate(label)):
            return True
    return False

def _email_excluded(e):
    local, _, dom = e.rpartition('@')
    local, dom = local.lower(), dom.lower().rstrip('.')
    if any(dom == d or dom.endswith('.' + d) for d in EMAIL_OK):
        return True
    if dom.rsplit('.', 1)[-1] in EMAIL_OK_TLD:
        return True
    if local.startswith(('noreply', 'no-reply', 'no_reply')):
        return True
    return 'noreply' in re.split(r'[._+-]', local) or 'noreply' in dom.split('.')
def _email_is_ssh_remote(line, m):
    local = m.group(0).split('@', 1)[0]
    if local != 'git':
        return False
    nxt = line[m.end()] if m.end() < len(line) else ''
    if nxt == ':':
        return True
    return nxt == '/' and line[:m.start()].endswith('://')

def email_hits(line):
    for m in EMAIL_LETTERS.finditer(line):
        if (_email_is_address(EMAIL.match(line, m.start()).group(0))
                and not _email_is_ssh_remote(line, m) and not _email_excluded(m.group(0))):
            yield m
_HOME_NAME_STOP = ''.join(sorted(set(' \t\n\r"\'`=;|&<>,([{:' + '/)]}\\')))
_HOME_NAME_CLASS = '[^' + re.escape(_HOME_NAME_STOP) + ']+'
HOME = re.compile(
    r'(?:/Users/|\\/Users\\/)(' + _HOME_NAME_CLASS + r')'
    r'|(?:/home/|\\/home\\/)(' + _HOME_NAME_CLASS + r')'
    r'|([A-Za-z]):\\Users\\([^\\\s"\'`]+)')
HOME_OK = {'victim', 'you', 'user', 'username', 'USERNAME', 'me', 'name', 'someone', 'alice', 'bob'}
_HOME_INTRODUCER = set(' \t\n\r"\'`=;|&<>,([{:')

def _home_marker_position(line, i):
    while True:
        k = i - 1
        while k >= 0 and line[k] in ' \t':
            k -= 1
        if k < 0:
            return True
        if line[k] not in '>"\'`':
            return False
        i = k

def _home_flag_glued(line, start):
    j = start - 1
    if j < 0 or not (line[j].isalnum() or line[j] in '._'):
        return False
    k = j
    while k >= 0 and (line[k].isalnum() or line[k] in '._'):
        k -= 1
    if k < 0 or line[k] != '-':
        return False
    flag_start = k - 1 if k >= 1 and line[k - 1] == '-' else k
    if _home_marker_position(line, flag_start):
        return False
    prev = line[flag_start - 1]
    if prev == '+':
        return not _home_marker_position(line, flag_start - 1)
    return prev in _HOME_INTRODUCER

def _home_is_rooted(line, start, kind):
    if kind == 'windows':
        if start == 0:
            return True
        prev = line[start - 1]
        if prev == '\\':
            k = start - 1
            while k >= 0 and line[k] in '\\?.':
                k -= 1
            return k < 0 or line[k] in _HOME_INTRODUCER
        if prev.isalnum() or prev in '._$%~/':
            return False
        return True
    if start == 0:
        return True
    j = start - 1
    ch = line[j]
    if _home_flag_glued(line, start):
        return True
    if ch in '+-*':
        if ch == '*':
            return False
        if j == 0:
            return True
        prev = line[j - 1]
        return not (prev.isalnum() or prev in '._')
    if ch.isalnum() or ch in '._~$%\\)]}':
        return False
    return True

def _home_name_ok(name):
    return bool(
        name
        and re.match(r'^[\w.-]{2,}$', name)
        and name not in HOME_OK
        and not name.startswith('.')
    )

def home_hits(line):
    for m in HOME.finditer(line):
        if m.group(3) is not None:
            name = m.group(4)
            kind = 'windows'
        else:
            name = m.group(1) or m.group(2)
            kind = 'posix'
        if not _home_name_ok(name):
            continue
        if _home_is_rooted(line, m.start(), kind):
            if m.group(0) in allow_homes:
                allow_homes[m.group(0)] += 1
                continue
            yield m, name
PLACEHOLDER_VAL = re.compile(
    r'(?i)(?:example|dummy|placeholder|changeme|replaced?[-_]|redacted|sample|do-not-leak|POC'
    r'|fake|bogus|not[-_ ]?a?[-_ ]?real|no[-_ ]?such'
    r'|<[a-z_]|\{\{|\$\{|\{[a-z]+:|xxxx|your[-_]'
    r'|(?:\.\.\.|\u2026)(?=["\'\s]|$)'
    r'|(?:^|[\s"\'=:])([A-Za-z0-9])\1{5,}(?=["\'\s]|$))')
SUPPRESS = 'leak-ok'

_KEY_TRIGGER = r'(?:api[_.-]?key|secret|token|password|passwd|authorization|bearer)'
_KEY_SUFFIX = (r'(?:[_.-](?:key|secret|token|password|passwd|pass|pwd'
               r'|access|base|fallbacks|hash)){0,4}')
_KEY_CAMEL = (
    r'(?-i:[a-z][a-z0-9]{0,38}(?:Secret|Token|Password|Passwd|Authorization|Bearer))'
    r'|(?-i:(?:[A-Z][a-z0-9]{1,20}){1,4}(?:Secret|Token|Password|Passwd|Authorization|Bearer))'
    r'|(?-i:[a-z0-9]{0,24}(?i:api|secret|private|access|auth|client|app)Key)'
)
_KEY = (
    r'(?<![A-Za-z0-9_.])'
    r'(?:[A-Za-z0-9]{1,40}[_.-]){0,6}'
    r'(?:' + _KEY_TRIGGER + r'|' + _KEY_CAMEL + r')' + _KEY_SUFFIX +
    r'(?![A-Za-z0-9_.-])'
)
_KEY_SEP = r'\s*["\']?\s*[:=]\s*'
_CRED = r'[A-Za-z0-9._~+/=-]'

SECRET = [
    ('sk- key', re.compile(r'\bsk-[A-Za-z0-9][A-Za-z0-9_-]{15,}')),
    ('gh token', re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}')),
    ('gh fine-grained PAT', re.compile(r'\bgithub_pat_[A-Za-z0-9_]{20,}')),
    ('AWS key', re.compile(r'AKIA[0-9A-Z]{16}')),

    ('Slack token', re.compile(r'\b(?:xoxe\.)?(?:xox[abeoprs]|xapp|xwfp)-[A-Za-z0-9-]{10,}')),
    ('Stripe key', re.compile(r'\b(?:sk|pk|rk)_(?:live|test|org)_[A-Za-z0-9]{16,}')),
    ('Google API key', re.compile(r'\bAIza[A-Za-z0-9_-]{30,}')),
    ('Twilio SID', re.compile(r'\b(?:AC|SK)[0-9a-fA-F]{32}\b')),
    ('SendGrid key', re.compile(r'\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}')),
    ('npm token', re.compile(r'\bnpm_[A-Za-z0-9]{30,}')),
    ('npmrc auth 行', re.compile(
        r'(?i)(?<![A-Za-z0-9_])_(?:authtoken|auth|password)(?![A-Za-z0-9_])\s*=\s*\S{8,}')),
    ('接続文字列の password', re.compile(
        r'(?i)\b(?:postgresql|postgres|mysqlx?|rediss?|mongodb|amqps?)(?:\+srv)?'
        r'://[^\s:@/]{0,64}:[^\s:@/]{1,128}@')),
    ('netrc password 行', re.compile(r'(?i)^\s*password\s+\S{6,}\s*$')),
    ('Set-Cookie session', re.compile(
        r'(?i)\bset-cookie\s*:\s*[A-Za-z0-9_.-]{1,40}=[A-Za-z0-9._~+/-]{16,}')),
    ('curl -u 資格情報', re.compile(
        r'(?i)\bcurl\b[^\n]{0,200}?\s-{1,2}(?:user|u)[=\s]+["\']?'
        r'[^\s:"\']{1,64}:[^\s"\'$][^\s"\']{2,127}')),
    ('docker login -p', re.compile(
        r'(?i)\bdocker\b[^\n]{0,120}?\blogin\b[^\n]{0,200}?\s-{1,2}(?:password|p)[=\s]+'
        r'["\']?[^\s"\'$]\S{2,}')),
    ('PEM 秘密鍵', re.compile(r'-----BEGIN (?:[A-Z0-9][A-Z0-9 .-]{0,40} )?PRIVATE KEY(?: BLOCK)?-----')),
    ('secret 代入', re.compile(r'(?i)' + _KEY + _KEY_SEP + r'["\'][^"\']{12,}["\']')),
    ('secret 代入(引用符なし)', re.compile(r'(?i)' + _KEY + _KEY_SEP + r'[A-Za-z0-9_+-]{12,}(?![A-Za-z0-9_+.(\[-])')),
    ('HTTP 認証ヘッダ', re.compile(
        r'(?i)(?:\b(?:proxy-)?authorization\s*["\']?\s*[:=]\s*["\']?\s*'
        r'(?:bearer|basic|digest|negotiate|token|apikey)|\bbearer)'
        r'\s+(?=' + _CRED + r'{16,})' + _CRED + r'*[0-9./+=]' + _CRED + r'*')),
]

_PROSE_RUN = re.compile(r'^(?:[a-z]+|[A-Z][a-z]*)$')
_ASSIGN_LEAD = frozenset({
    'export', 'set', 'setenv', 'env', 'declare', 'local', 'readonly',
    'const', 'let', 'var', 'define', 'sudo', 'echo', 'printf',
})


def _secret_value_is_word_shaped(val):
    if not val or val.startswith('-') or val.endswith('-') or '--' in val:
        return False
    return all(_PROSE_RUN.match(r) for r in val.split('-'))


def _secret_key_in_prose(line, start):
    j = start - 1
    if j < 0:
        return False
    if line[j].isalpha() and not line[j].isascii():
        return True
    if line[j] not in ' \t':
        return False
    while j >= 0 and line[j] in ' \t':
        j -= 1
    if j < 0:
        return False
    k = j
    while k >= 0 and (line[k].isalpha() or line[k] == "'"):
        k -= 1
    if k == j:
        return False
    if k >= 0 and line[k] not in ' \t':
        return False
    word = line[k + 1:j + 1]
    if not any(c.isalpha() for c in word):
        return False
    return word.lower() not in _ASSIGN_LEAD


def secret_is_prose(line, m):
    key, sep, val = m.group(0).partition(':')
    if not sep:
        return False
    if '"' in key or "'" in key:
        return False
    val = val.strip()
    if not _secret_value_is_word_shaped(val):
        return False
    if _secret_key_in_prose(line, m.start()):
        return True
    return val.count('-') >= 2


DATA_EXT = re.compile(r'\.(xlsx|xls|pdf|docx|doc|pptx|ppt|zip|db|sqlite3?)$', re.I)
DATA_EXT_TEXT = re.compile(r'\.(csv|tsv)$', re.I)
TEXT_EXT = re.compile(r'\.(md|py|ts|js|tsx|jsx|sh|json|yml|yaml|txt|html|css|toml|cfg|ini|env|example)$', re.I)

DATAOK_OID = re.compile(r'^[0-9a-f]{12,64}$')

def load_dataok(path):
    entries, bad = {}, []
    if not path or not os.path.exists(path):
        return entries, bad
    for raw in open(path, encoding='utf-8', errors='replace'):
        t = raw.split('#', 1)[0].strip()
        if not t:
            continue
        parts = t.rsplit(None, 1)
        if len(parts) != 2 or not DATAOK_OID.match(parts[1]):
            bad.append((t, 'path + blob oid(先頭12桁以上・16進) の形でない'))
            continue
        p, oid_pfx = parts
        if DATA_EXT.search(p):
            bad.append((t, 'binary データは宣言できない(中身を走査しない class の ack は次の変更を黙って通す)'))
            continue
        if not DATA_EXT_TEXT.search(p):
            bad.append((t, 'csv/tsv 以外は DATAFILE warn の対象外なので宣言も対象外'))
            continue
        entries.setdefault(unicodedata.normalize('NFC', p), []).append([oid_pfx, 0])
    return entries, bad

dataok, bad_dataok = load_dataok(dataok_path)
dataok_seen = set()
if bad_dataok:
    failure('invalid data acknowledgement', 'repair .leak-dataok using the reported constraints and rerun the scan')
    print('GATE: error (.leak-dataok の項目が不正 ── 検出器を無効化しかねない)')
    for entry, why in bad_dataok:
        print(f'  {entry}  ── {why}')
    sys.exit(2)

hits = {'SECRET': [], 'EMAIL': [], 'HOMEPATH': [], 'DENY': [], 'DATAFILE': [], 'DATAFILE_TEXT': [],
        'VENDORED': [], 'SUBMODULE': []}
stale = []
prose_skips = []
QUOTED_SUPPRESS = re.compile(r"['\"`]" + SUPPRESS + r"['\"`]")

def suppression_marker(line):
    spans = [m.span() for m in QUOTED_SUPPRESS.finditer(line)]
    start = 0
    while True:
        at = line.find(SUPPRESS, start)
        if at < 0:
            return False
        end = at + len(SUPPRESS)
        if not any(qs <= at and end <= qe for qs, qe in spans):
            return True
        start = end


def matches_any(line):
    for _, rx in SECRET:
        m = rx.search(line)
        if m and not PLACEHOLDER_VAL.search(m.group(0)) and not secret_is_prose(line, m):
            return True
    if any(True for _ in email_hits(line)):
        return True
    for _m, _name in home_hits(line):
        return True
    return any(True for _ in deny_hits(line))

n_enumerated = len(records)
n_scanned = 0
n_from_object = 0
n_from_wt = 0
n_wt_absent = 0
n_obj_fallback = 0
n_datafile = 0
n_datafile_opened = 0
n_binary = 0
n_submodule = 0
n_unread = 0
n_suppressed = 0
n_mentioned = 0
n_dataok = 0
n_unscanned = 0
unread_paths = []
submodule_paths = []
submodule_runs = []
n_submodule_scanned = 0
wt_fallback_paths = []
obj_fallback_paths = []

def scan_lines(f, lines):
    global n_suppressed, n_mentioned
    for i, line in enumerate(lines, 1):
        if suppression_marker(line):
            n_suppressed += 1
            if not matches_any(line):
                stale.append(f'{f}:{i}')
            continue
        if SUPPRESS in line:
            n_mentioned += 1
        for label, rx in SECRET:
            m = rx.search(line)
            if m and not PLACEHOLDER_VAL.search(m.group(0)):
                if secret_is_prose(line, m):
                    prose_skips.append(f'{f}:{i}')
                    continue
                g = m.group(0)
                hits['SECRET'].append(f'{f}:{i}  [{label}]  len={len(g)} head={g[:4]}...')
        for m in email_hits(line):
            local, _, dom = m.group(0).partition('@')
            hits['EMAIL'].append(f'{f}:{i}  {local[:2]}***@{dom}')
        for m, name in home_hits(line):
            hits['HOMEPATH'].append(f'{f}:{i}  {m.group(0).replace(name, name[:1] + "***")}')
        for scope, tlen in deny_hits(line):
            hits['DENY'].append(f'{f}:{i}  <denylist/{scope}: ***({tlen})>')

def scan_submodule(f, oid):
    def error(reason):
        return 2, f'GATE: error (submodule {reason})\n'

    if not oid:
        return error('記録された commit が不明')
    try:
        try:
            checkout = os.stat(f)
        except FileNotFoundError:
            return None
        if not stat.S_ISDIR(checkout.st_mode):
            return error('checkout がディレクトリでない')
        try:
            os.lstat(os.path.join(f, '.git'))
        except FileNotFoundError:
            return None
        r = git('rev-parse', '--show-toplevel', cwd=f)
        if r.returncode or os.path.realpath(os.fsdecode(r.stdout).strip()) != os.path.realpath(f):
            return error('repository を読めない')
        r = subprocess.run(GIT + ['cat-file', '--batch-check'], cwd=f,
                           input=(oid + '\n').encode('ascii'), capture_output=True)
        if r.returncode or r.stderr:
            return error('commit の照合に失敗')
        fields = r.stdout.strip().split()
        if fields == [oid.encode('ascii'), b'missing']:
            return None
        if len(fields) != 3 or fields[0] != oid.encode('ascii') or fields[1] != b'commit':
            return error('記録された object が commit でない / 応答が不正')
        tree = git('ls-tree', '-r', '-z', oid, cwd=f)
        if tree.returncode:
            return error('tree を列挙できない')
        r = subprocess.run(['sh', os.path.join(here, 'leak_scan.sh'),
                            '--records-from', '/dev/stdin'], cwd=f, input=tree.stdout,
                           capture_output=True)
        out = r.stdout.decode('utf-8', errors='backslashreplace')
        if r.returncode not in (0, 1):
            out += r.stderr.decode('utf-8', errors='backslashreplace')
        if r.returncode not in (0, 1, 2) or not any(
                ln.startswith('GATE:') for ln in out.splitlines()):
            return error(f'走査が異常終了 (exit {r.returncode})')
        return r.returncode, out
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return error(f'走査を実行できない ({type(exc).__name__})')

ARCHIVE_MEMBER_MAX = 50 * 1024 * 1024

def scan_archive(f, data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, zipfile.LargeZipFile):
        return None
    n_text = n_skip = 0
    for info in z.infolist():
        if info.is_dir():
            continue
        if info.file_size > ARCHIVE_MEMBER_MAX:
            n_skip += 1
            continue
        try:
            body = z.read(info)
        except Exception:
            n_skip += 1
            continue
        if is_binary_head(body[:SNIFF_N]):
            n_skip += 1
            continue
        n_text += 1
        scan_lines(f'{f}!{info.filename}', decode_text(body).split('\n'))
    return n_text, n_skip

for f, fmode, oid in records:
    if fmode == '160000':
        n_submodule += 1
        run = scan_submodule(f, oid)
        if run is None:
            n_unscanned += 1
            submodule_paths.append(f)
            continue
        n_submodule_scanned += 1
        n_scanned += 1
        n_from_object += 1
        rc, out = run
        submodule_runs.append((f, rc, out))
        if rc == 1:
            hits['SUBMODULE'].append(f)
        elif rc == 0 and any(ln.startswith('GATE: warn') for ln in out.splitlines()):
            n_unscanned += 1
        elif rc != 0:
            operational_errors.append(f'{f}: submodule の走査が error で止まった')
            n_unread += 1
            n_unscanned += 1
            unread_paths.append(f'{f}  (submodule の走査が error で止まった ── 下の [SUBMODULE] を見る)')
        continue
    if DATA_EXT.search(f):
        n_datafile += 1
        data, origin, note = get_content(f, oid, src_pref, sniff=False)
        members = None
        if data is not None and data is not BINARY and data[:4] == b'PK\x03\x04':
            members = scan_archive(f, data)
        if members is None:
            hits['DATAFILE'].append(f)
            n_unscanned += 1
            continue
        n_datafile_opened += 1
        hits['DATAFILE'].append(f'{f}  (zip 展開: text member {members[0]} 件を走査・未走査 member {members[1]} 件)')
        n_scanned += 1
        if origin == 'object':
            n_from_object += 1
        else:
            n_from_wt += 1
        if note == 'object-fallback':
            n_obj_fallback += 1
            n_unscanned += 1
            obj_fallback_paths.append(f)
        continue
    if DATA_EXT_TEXT.search(f):
        dataok_seen.add(unicodedata.normalize('NFC', f))
        acks = dataok.get(unicodedata.normalize('NFC', f))
        matched = None
        if acks and oid:
            for a in acks:
                if oid.startswith(a[0]):
                    matched = a
                    break
        if matched:
            matched[1] += 1
            n_dataok += 1
        elif acks and oid:
            hits['DATAFILE_TEXT'].append(
                f'{f}  (宣言の oid と不一致 ── 中身が変わった。再確認して更新: {f} {oid[:12]})')
        elif oid:
            hits['DATAFILE_TEXT'].append(
                f'{f}  (確認済みなら .leak-dataok へ1行: {f} {oid[:12]})')
        else:
            hits['DATAFILE_TEXT'].append(f'{f}  (oid 不明の走査 ── dataok は照合できない)')
    sniff = not TEXT_EXT.search(f)
    data, origin, note = get_content(f, oid, src_pref, sniff)
    if data is None:
        n_unread += 1
        n_unscanned += 1
        unread_paths.append(f'{f}  ({note})')
        continue
    off_subject = note == 'object-fallback'
    if note and note.startswith('worktree-fallback:'):
        n_wt_absent += 1
        wt_fallback_paths.append(f'{f}  ({note.split(":", 1)[1]})')
    elif off_subject:
        n_obj_fallback += 1
        obj_fallback_paths.append(f)
    if data is BINARY:
        n_binary += 1
        n_unscanned += 1
        continue
    if off_subject:
        n_unscanned += 1
    lines = decode_text(data).split('\n')
    n_scanned += 1
    if origin == 'object':
        n_from_object += 1
    else:
        n_from_wt += 1
    scan_lines(f, lines)

blobs.close()

_top = top or os.getcwd()

_vendor_notice = {}

def _vendor_root(path):
    parts = path.split('/')
    if len(parts) < 4 or parts[0] != 'skills' or parts[2] != 'vendor':
        return None
    pkg = '/'.join(parts[:2])
    if pkg not in _vendor_notice:
        _vendor_notice[pkg] = os.path.isfile(os.path.join(_top, parts[0], parts[1], 'NOTICE.md'))
    return pkg + '/vendor/' if _vendor_notice[pkg] else None

for _k in ('SECRET', 'EMAIL', 'HOMEPATH', 'DENY'):
    _keep = []
    for _h in hits[_k]:
        _root = _vendor_root(_h.split(':', 1)[0])
        if _root:
            hits['VENDORED'].append(f'{_h}  <{_k} ── {_root} は NOTICE.md 宣言下の donor>')
        else:
            _keep.append(_h)
    hits[_k] = _keep

hard = sum(len(hits[k]) for k in ('SECRET', 'EMAIL', 'HOMEPATH', 'DENY', 'SUBMODULE'))
warn = len(hits['DATAFILE']) + len(hits['DATAFILE_TEXT']) + len(hits['VENDORED'])

def dump(k, title, cap=25):
    if hits[k]:
        print(f'\n[{k}] {title}  ({len(hits[k])})')
        for h in hits[k][:cap]:
            print('  ' + h)
        if len(hits[k]) > cap:
            print(f'  … 他 {len(hits[k]) - cap} 件')

dump('SECRET', 'API key/token/秘密鍵 ── commit 厳禁')
dump('EMAIL', '個人 email ── placeholder/noreply へ')
dump('HOMEPATH', '絶対ホームパス ── ~ / $HOME へ相対化')
dump('DENY', 'denylist 語(実名/勤務先/顧客名)── redact か除外')
dump('DATAFILE', 'binary データ(中身は未走査)── 実/顧客データでないか確認(問題なら .gitignore へ)')
dump('DATAFILE_TEXT', 'テキストデータ csv/tsv(中身は走査済み)── 実/顧客データでないか人が確認')
dump('VENDORED', 'NOTICE.md 宣言下の donor tree の hit(fail にしない)'
                 '── 直せないので通すが、本物の credential でないかは人が見る')

if dataok:
    used = [(p, a[0], a[1]) for p, acks in sorted(dataok.items()) for a in acks if a[1]]
    unused = [(p, a[0]) for p, acks in sorted(dataok.items()) for a in acks
              if not a[1] and (p in dataok_seen or src_pref == 'worktree')]
    if used:
        print(f'\n[DATAOK] .leak-dataok が確認済みとして抑制した csv/tsv  ({sum(u[2] for u in used)})')
        for p, pfx, n in used:
            print(f'  {p}  {pfx[:12]}  {n} 件')
    if unused:
        print(f'\n[STALE-DATAOK] 何も抑制していない宣言(候補・情報のみ・fail にしない)  ({len(unused)})')
        for p, pfx in unused:
            print(f'  {p}  {pfx[:12]}  ── 中身が変わったか、path が走査集合に居ない')

if allow_homes:
    used = {e: n for e, n in allow_homes.items() if n}
    unused = sorted(e for e, n in allow_homes.items() if not n)
    if used:
        print(f'\n[ALLOWHOME] .leak-allowhome が抑制した HOMEPATH  ({sum(used.values())})')
        for e in sorted(used):
            print(f'  {e}  {used[e]} 件')
    if unused:
        print(f'\n[STALE-ALLOWHOME] 何も抑制していない宣言(候補・情報のみ・fail にしない)  ({len(unused)})')
        for e in unused:
            print('  ' + e)

if stale:
    print(f'\n[STALE-SUPPRESSION] `leak-ok` が何も抑制していない行(候補・情報のみ・fail にしない)  ({len(stale)})')
    for h in stale[:25]:
        print('  ' + h)
    if len(stale) > 25:
        print(f'  … 他 {len(stale) - 25} 件')

print()
origin = []
if n_from_object:
    origin.append(f'object {n_from_object}')
if n_from_wt:
    origin.append(f'作業ツリー {n_from_wt}')
origin_s = f'(読んだ中身: {", ".join(origin)})' if origin else ''
print(f'[SCAN-SET] 列挙 {n_enumerated} 件 / 本文走査 {n_scanned} {origin_s}'.rstrip())
if expect_n != '':
    print(f'  照合: 第二経路(-s 無し / --name-only の NUL 数)も {expect_n} 件 ── 列挙は一致')

reasons = []
if n_datafile - n_datafile_opened:
    reasons.append(f'binary データ {n_datafile - n_datafile_opened}(名前で判定・DATAFILE で報告)')
if n_binary:
    reasons.append(f'binary skip {n_binary}(NUL 混じり)')
if n_submodule - n_submodule_scanned:
    reasons.append(f'submodule {n_submodule - n_submodule_scanned}(checkout されていない / commit が手元に無い)')
if n_unread:
    reasons.append(f'内容取得不能 {n_unread}')
if n_obj_fallback:
    reasons.append(f'対象ずれ {n_obj_fallback}(blob を読めず作業ツリーで代替)')
if reasons:
    print(f'  未走査/対象ずれ {n_unscanned} 件(record 実数)── 理由別: ' + ' / '.join(reasons))
    print('  この件数が黙って増えるのが「検査せずに pass」── pass を clean と読む前にここを見る')
for p in submodule_paths[:10]:
    print(f'  [UNSCANNED submodule] {p}')
if len(submodule_paths) > 10:
    print(f'  … 他 {len(submodule_paths) - 10} 件')
for p, rc, out in submodule_runs:
    tail = next((ln for ln in reversed(out.splitlines()) if ln.startswith('GATE:')), f'exit {rc}')
    print(f'  [SUBMODULE] {p} ── {tail}')
    for ln in out.splitlines():
        if ln.startswith('GATE:') or not ln.strip():
            continue
        print(f'    {p}/ {ln}' if ln[:1] != ' ' and ln[:1] != '[' else f'    {ln}')
for p in unread_paths[:10]:
    print(f'  [UNSCANNED] {p}')
if len(unread_paths) > 10:
    print(f'  … 他 {len(unread_paths) - 10} 件')
if n_wt_absent:
    print(f'  作業ツリーから読めず object から読んだ: {n_wt_absent} 件')
    for p in wt_fallback_paths[:10]:
        print(f'    {p}')
    if len(wt_fallback_paths) > 10:
        print(f'    … 他 {len(wt_fallback_paths) - 10} 件')
if n_obj_fallback:
    print(f'  blob を読めず作業ツリーで代替した: {n_obj_fallback} 件(公開される中身とは限らない)')
    for p in obj_fallback_paths[:10]:
        print(f'    [SUBJECT-MISMATCH] {p}')
    if len(obj_fallback_paths) > 10:
        print(f'    … 他 {len(obj_fallback_paths) - 10} 件')
if n_suppressed:
    print(f'  `leak-ok` で全検出器を通さなかった行: {n_suppressed}')
if n_mentioned:
    print(f'  `leak-ok` に言及しただけで抑制しなかった行: {n_mentioned}(引用符/backtick 内 ── 印ではない)')
if n_dataok:
    print(f'  .leak-dataok で DATAFILE warn を抑制した csv/tsv: {n_dataok}(中身の走査は実施)')
if prose_skips:
    print(f'  散文の見出しコロンと判定して SECRET を撃たなかった箇所: {len(prose_skips)}')
    for p in prose_skips[:10]:
        print(f'    [SECRET-PROSE] {p}')
    if len(prose_skips) > 10:
        print(f'    … 他 {len(prose_skips) - 10} 件')

if deny_terms:
    scopes = sorted({s for s, _, _, _ in deny_terms})
    print(f'[DENY-INSTRUMENT] 検出器 active ── 語 {len(deny_terms)} 件 (scope: {", ".join(scopes)})')
else:
    print('[DENY-INSTRUMENT] 検出器 inactive ── denylist に有効語なし(実名/顧客名は未検査。0 件は clean の意味ではない)')
    print('  repo 単位で張る: $(git rev-parse --git-common-dir)/leak-denylist (`re:` で pattern も可)')

if linked_worktree and not deny_common_path and not exempt_common_path:
    print('[DENY-SCOPE] linked worktree ── repo スコープの宣言が git common dir に無い')
    print('  本体 worktree の <repo root>/.leak-* はここからは読めない。宣言があるなら')
    print('  $(git rev-parse --git-common-dir)/leak-denylist へ移すと全 worktree で効く')

if exempt_terms:
    hit = {t: n for t, n in exempt_terms.items() if n}
    stale = [t for t, n in exempt_terms.items() if not n]
    if hit:
        print(f'[DENY-EXEMPT] この repo が global から外した語  ({len(hit)})')
        for t in hit:
            print(f'  ***({len(t)})  <.leak-denyexempt>')
    if stale:
        print(f'[STALE-DENYEXEMPT] global に無い宣言(候補・情報のみ・fail にしない)  ({len(stale)})')
        for t in stale:
            print(f'  ***({len(t)})  global denylist に該当語なし ── 語が変わったか、宣言が要らなくなった')
if operational_errors:
    print(f'[OPERATIONAL-ERROR] {len(operational_errors)} 件')
    for error in operational_errors:
        print('  ' + error)
if hard:
    failure(f'private content detected ({hard} hits)',
            'redact or replace the reported values, keep real data out of Git, and rerun the same scan before committing')
    print(f'GATE: fail (巻き込み危険 {hard} 件 ── 上を redact / placeholder / .gitignore で処置してから commit)')
    if hits['DATAFILE'] or hits['DATAFILE_TEXT']:
        print('  ※ DATAFILE(warn)も併せて確認')
    print('  .gitignore 追記案(実データ/秘密はローカル退避先を gitignore):')
    for f in (hits['DATAFILE'] + [h.split('  (', 1)[0] for h in hits['DATAFILE_TEXT']])[:10]:
        print(f'    {f}')
    sys.exit(1)
if operational_errors:
    failure('scan could not read all required content',
            'repair the reported OPERATIONAL-ERROR paths or objects and rerun the same scan')
    print('GATE: error (内容取得不能 ── 上の [OPERATIONAL-ERROR] を見る)')
    sys.exit(2)
if n_scanned == 0 and n_unread > 0:
    failure('no enumerated content could be read',
            'repair the reported UNSCANNED paths or objects and rerun the same scan')
    print(f'GATE: error (列挙 {n_enumerated} 件のうち1件も中身を読めていない ── 検査できていない = 安全ではない)')
    print('  上の [UNSCANNED] を見る。列挙側(git の path 出力)か読み取り側の故障で、0 件 hit は clean の意味ではない')
    sys.exit(2)
if warn or n_unscanned:
    bits = []
    if hits['DATAFILE']:
        bits.append(f'binary データ {len(hits["DATAFILE"])} 件(zip 展開 {n_datafile_opened} 件は member を走査・他は未走査)')
    if hits['DATAFILE_TEXT']:
        bits.append(f'テキストデータ {len(hits["DATAFILE_TEXT"])} 件(走査済み・確認済みなら .leak-dataok)')
    if hits['VENDORED']:
        bits.append(f'donor tree の hit {len(hits["VENDORED"])} 件(NOTICE.md 宣言下・直せない)')
    if n_unscanned - (n_datafile - n_datafile_opened) > 0:
        bits.append(f'未走査/対象ずれ {n_unscanned - (n_datafile - n_datafile_opened)} 件')
    print(f'GATE: warn ({" / ".join(bits)} ── 実/顧客データでなく、未走査が想定どおりなら通してよい)')
    sys.exit(0)
print(f'GATE: pass (PII/secret/実データの巻き込みなし ── {n_scanned} 件を全数走査)')
sys.exit(0)
