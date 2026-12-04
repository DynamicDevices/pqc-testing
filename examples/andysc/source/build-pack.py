"""Build the shareable Dynamic Devices handoff. Assisted-by: Briar."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Flowable, KeepTogether
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import zipfile

# Embed the sans/mono faces so recipients get the intended layout, not viewer
# substitutions for the PDF's standard Helvetica/Courier names.
pdfmetrics.registerFont(TTFont('Helvetica', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('Helvetica-Bold', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
pdfmetrics.registerFont(TTFont('Courier', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'))
pdfmetrics.registerFontFamily('Helvetica', normal='Helvetica', bold='Helvetica-Bold')

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / 'CheerLightsQ-for-AndySC-v2.pdf'
BANNER = ROOT / 'assets' / 'dynamic-devices-banner.png'
NAVY = colors.HexColor('#07111F')
INK = colors.HexColor('#233342')
MUTED = colors.HexColor('#536373')
MIST = colors.HexColor('#F1F5F8')
TEAL = colors.HexColor('#20D6D2')
PURPLE = colors.HexColor('#7557FF')
W = 511.28
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='TitleQ', fontName='Helvetica-Bold', fontSize=25, leading=29, textColor=NAVY, spaceAfter=11))
styles.add(ParagraphStyle(name='SubQ', fontName='Helvetica-Bold', fontSize=13, leading=17, textColor=NAVY, spaceBefore=13, spaceAfter=6))
styles.add(ParagraphStyle(name='BodyQ', fontName='Helvetica', fontSize=10.4, leading=15, textColor=INK, spaceAfter=8))
styles.add(ParagraphStyle(name='SmallQ', fontName='Helvetica', fontSize=9, leading=12.5, textColor=MUTED, spaceAfter=7))
styles.add(ParagraphStyle(name='TableQ', fontName='Helvetica', fontSize=9.4, leading=13, textColor=INK))
styles.add(ParagraphStyle(name='MonoQ', fontName='Courier', fontSize=8.6, leading=12, textColor=INK, spaceAfter=8))

class Banner(Flowable):
    def __init__(self, section):
        Flowable.__init__(self)
        self.width = W
        self.height = W * 420 / 2480
        self.section = section
    def draw(self):
        c = self.canv
        c.drawImage(str(BANNER), 0, 0, width=self.width, height=self.height)
        # Preserve the approved graphic mark, wordmark, tagline and colour rule.
        # Replace only the example project wording on the banner's right.
        x = self.width * .575
        c.setFillColor(NAVY)
        c.rect(x, 3, self.width-x, self.height-3, fill=1, stroke=0)
        c.setFillColor(TEAL)
        c.setFont('Helvetica-Bold', 8)
        c.drawString(x+10, self.height-24, 'A LITTLE COLOUR. NEW PROTECTION.')
        c.setFillColor(colors.white)
        c.setFont('Helvetica-Bold', 20)
        c.drawString(x+10, self.height-48, 'CheerLightsQ')
        c.setFont('Helvetica', 9)
        c.drawString(x+10, self.height-65, self.section)

def p(text, style='BodyQ'):
    return Paragraph(text, styles[style])

def table(rows, widths):
    result = Table([[p(escape(a), 'TableQ'), p(escape(b), 'TableQ')] for a,b in rows], colWidths=widths, hAlign='LEFT')
    result.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'TOP'), ('LEFTPADDING',(0,0),(-1,-1),10),
        ('RIGHTPADDING',(0,0),(-1,-1),10), ('TOPPADDING',(0,0),(-1,-1),7),
        ('BOTTOMPADDING',(0,0),(-1,-1),7), ('ROWBACKGROUNDS',(0,0),(-1,-1),[MIST,colors.white]),
        ('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#DCE2E8'))]))
    return result

def footer(c, doc):
    c.saveState()
    c.setStrokeColor(colors.HexColor('#DCE2E8'))
    c.line(42,38,553.28,38)
    c.setFont('Helvetica',8)
    c.setFillColor(MUTED)
    c.drawString(42,25,'Dynamic Devices  |  4 December 2026  |  Version 2')
    c.drawRightString(553.28,25,f'{doc.page}')
    c.restoreState()


story=[
 Banner('AndySC handoff - version 2'), Spacer(1,20),
 p('Your page. One URL change.', 'TitleQ'),
 p('Andy, this version keeps your colour tiles and your existing AJAX request. A small HTTPS adapter receives the colour, then publishes it to a PQC-secured MQTT broker. The broker password stays on the server.'),
 p('What is in the pack', 'SubQ'),
 p('A Dockerfile, Compose configuration and shell wrapper start an independent lab with Nginx HTTPS, Mosquitto MQTTS and native secure WebSockets. The pack includes the adapter, a one-line patch for your page, a separate example UI, tests and reviewable inventories. Your full HTML is not redistributed. No live site has been changed.'),
 p('Change just the webhook address', 'SubQ'),
 p('In your current page, replace the existing <font name="Courier">webhookUrl</font> assignment with your own Docker host\'s address:'),
 p("const webhookUrl =<br/>&nbsp;&nbsp;'https://YOUR-LAB-HOST:8090/api/cheerlights';", 'MonoQ'),
 p('Keep the existing <font name="Courier">fetch()</font>, JSON request and result handling. The adapter accepts <font name="Courier">{&quot;colour&quot;:&quot;purple&quot;}</font>, returns <font name="Courier">{&quot;success&quot;:1}</font> on broker acknowledgement, and uses the error responses and HTTP429 your page already handles.'),
 p('Use your actual DNS name, not the placeholder. This endpoint is supplied by the new Docker pack; it is <b>not yet deployed on mqtt.dynamicdevices.co.uk</b>. The included same-origin HTML uses <font name="Courier">/api/cheerlights</font>.'),
 p('Start the local lab', 'SubQ'),
 p('Install Docker Engine/Desktop with Compose v2. From the unpacked directory:'),
 p('cd docker<br/>sh docker.sh build<br/>sh docker.sh init localhost https://stanford-clark.com<br/>sh docker.sh up<br/>sh docker.sh test', 'MonoQ'),
 p('Open <font name="Courier">https://localhost:8090/</font>. Choose the Andy-style HTTP page at <font name="Courier">/cheerlights/</font>. Your original UI sends colours; it is not a live subscriber. The separate <font name="Courier">/direct/</font> page is the direct-browser MQTT experiment, with its intentionally public demo identity.'),
 p('A successful HTTP response means the broker accepted the message, not that every light changed. This is your independent lab, not a bridge to worldwide CheerLights or the Dynamic Devices broker.', 'SmallQ'),
 PageBreak(),
 Banner('Docker ports, certificates and access'), Spacer(1,20),
 p('Connect to your own Docker host', 'TitleQ'),
 table([('HTTPS pages and API','8090/TCP; default host mapping 127.0.0.1:8090:8090'),
        ('Native MQTTS','8890/TCP; default host mapping 127.0.0.1:8890:8890'),
        ('Direct MQTT over WSS','8891/TCP; default host mapping 127.0.0.1:8891:8891')],[133,W-133]),
 p('Docker\'s <font name="Courier">EXPOSE</font> only documents ports. Compose <font name="Courier">ports:</font> publishes them. The default is localhost only: someone on another computer cannot connect until you deliberately enable external access. There is no plaintext1883 listener or published adapter-backend port.'),
 p('For access from Andy\'s existing website', 'SubQ'),
 p('<b>1. Choose a real DNS name.</b> Initialise a fresh lab with that name instead of localhost. The certificate contains the supplied hostname plus localhost for internal acceptance. Do not silently replace an existing CA; use a new Compose project for a new identity.'),
 p('<b>2. Publish deliberately.</b> Copy <font name="Courier">docker/.env.example</font> to <font name="Courier">docker/.env</font>. Set <font name="Courier">BIND_ADDRESS</font> to a specific LAN address, or <font name="Courier">0.0.0.0</font> for all IPv4 interfaces. Check actual host/router ingress and NAT: Docker can bypass some firewall front ends. Publish only the ports you need.'),
 p('<b>3. Allow the website origin.</b> The init argument <font name="Courier">https://stanford-clark.com</font> enables its JSON POST and CORS preflight. Additional origins must be explicitly listed, comma-separated. If you change the external HTTPS port, include its exact browser origin too. CORS is not visitor authentication.'),
 p('Use your own lab certificate', 'SubQ'),
 p('Bootstrap generates fresh ML-DSA-65 CA and server keys; no shared private keys are distributed. The leaf lasts 30 days, the CA 365 days. Export only the public CA:'),
 p('sh docker.sh ca &gt; lab-ca.pem<br/>sh docker.sh fingerprint', 'MonoQ'),
 p('Independently verify the CA fingerprint before installing it as trusted. A human lab-only certificate exception is an alternative, after checking the displayed <b>leaf</b> fingerprint with the operator; it is not ordinary CA validation. Browser algorithm support is still required. The scripts do not alter trust stores or bypass TLS.'),
 p('No automatic renewal is included. Before expiry, create and verify a fresh project/CA. The CA signing key is not mounted into the running service. <font name="Courier">down</font> preserves private volumes; do not add <font name="Courier">-v</font> unless you intend to destroy their keys.', 'SmallQ'),
 PageBreak(),
 Banner('Review evidence - SBOM and CBOM'), Spacer(1,20),
 p('Review the build and its crypto', 'TitleQ'),
 p('The <font name="Courier">boms/</font> directory contains inventories for the exact Docker image used in the recorded tests. Regenerate them for your own build:'),
 p('sh docker.sh test<br/>sh docker.sh boms<br/>sh docker.sh versions', 'MonoQ'),
 table([('SBOM - SPDX 2.3','121 installed Debian packages and application-file SHA256 hashes. Package licences are NOASSERTION where not audited.'),
        ('CBOM - CycloneDX 1.6','Crypto algorithms, libraries, protocol policy and public certificate metadata. Each entry distinguishes observed or inferred evidence. No private keys, passwords or password hashes.'),
        ('Acceptance and provenance','Machine-readable test results, exact local image ID, actual package versions, native library linkage and source hashes.')],[133,W-133]),
 p('What PQC covers', 'SubQ'),
 p('All three listeners require <b>TLS 1.3</b>, <b>X25519MLKEM768</b> hybrid key exchange and <b>ML-DSA-65</b> authentication, with no classical fallback. Both the browser/API and adapter/broker hops must support this profile; the adapter verifies its broker\'s CA/name and hybrid group.'),
 p('This does not change TLS serving Andy\'s original website or Tailwind CDN. Direct WebSockets remain a separate test. The CBOM\'s SHA-1 is the WebSocket Upgrade proof, not certificate authentication.'),
 p('Checks completed for this pack', 'SubQ'),
 p('<b>25/25</b> strict protocol controls and <b>10/10</b> real adapter controls passed, including an HTTPS colour POST reaching an independent MQTTS subscriber. Six offline regression tests and both official inventory-schema checks passed. Runtime checks confirmed non-root UID10001, zero capabilities, no-new-privileges, seccomp and a read-only root filesystem.'),
 p('Tests used local Linux amd64 Docker and real CA/name verification, not internet, browser, ARM, ESP or Zephyr qualification. The image ID is a local configuration digest, not a registry digest. Current Debian 13 packages mean builds are repeatable, not bit-for-bit reproducible.'),
 p('The source, ZIP and review artifacts are published with the <link href="https://github.com/DynamicDevices/pqc-testing/releases/tag/andysc-pack-v2-20261204" color="#086C78"><u>AndySC v2 release</u></link>. See README, TEST-RESULTS and SHA256SUMS. Inventories are not a vulnerability scan, full licence audit, FIPS certification or exhaustive crypto discovery.', 'SmallQ'),
 p('Original colour-tile UI: Andy Stanford-Clark; no broader licence for his page is asserted. Dynamic Devices\' adapter/client contributions are MIT. This is a feasibility lab, not a production hosting service. (Briar helped draft this)', 'SmallQ')
]
doc=SimpleDocTemplate(str(PDF), pagesize=(595.28,841.89), leftMargin=42, rightMargin=42, topMargin=30, bottomMargin=48,
 title='CheerLightsQ - AndySC Docker handoff v2',author='Dynamic Devices; Assisted-by: Briar',
 subject='HTTP-to-MQTTS adapter, Docker ports and reviewable SBOM/CBOM')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(PDF)

