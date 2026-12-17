"""Доверенные центры сертификации для Почты и её вложений."""
import os
import ssl
import sys
from pathlib import Path


def load_mail_roots(context: ssl.SSLContext) -> None:
    context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    if context.cert_store_stats()['x509_ca'] or 'SSL_CERT_FILE' in os.environ or 'SSL_CERT_DIR' in os.environ:
        return
    # У Python с python.org в macOS собственный набор корневых сертификатов
    # может отсутствовать. Используем только системные пути, без скачивания.
    if sys.platform == 'darwin':
        bundles = ('/etc/ssl/cert.pem',)
    elif sys.platform.startswith('linux'):
        bundles = ('/etc/ssl/certs/ca-certificates.crt', '/etc/pki/tls/certs/ca-bundle.crt')
    else:
        return
    for path in bundles:
        if Path(path).is_file():
            context.load_verify_locations(cafile=path)
            break
