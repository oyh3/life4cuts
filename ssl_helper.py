import os
import datetime
import ipaddress
from pathlib import Path

def generate_self_signed_cert(cert_dir: Path, host_ip: str = "127.0.0.1"):
    """
    모바일/태블릿 브라우저(Safari, Chrome)에서 카메라(getUserMedia) 권한을 획득할 수 있도록
    자체 서명 SSL 인증서 (cert.pem, key.pem)를 자동 생성합니다.
    """
    cert_path = cert_dir / "cert.pem"
    key_path = cert_dir / "key.pem"

    if cert_path.exists() and key_path.exists():
        return str(cert_path), str(key_path)

    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization

        # 1. 개인 키 생성
        key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )

        # 2. 주체 및 발급자 정보 설정
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COUNTRY_NAME, "KR"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Life4CutBooth"),
            x509.NameAttribute(NameOID.COMMON_NAME, host_ip),
        ])

        # 3. SAN (Subject Alternative Names) 추가 (IP 및 localhost)
        san_list = [
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))
        ]
        try:
            if host_ip and host_ip != "127.0.0.1":
                san_list.append(x509.IPAddress(ipaddress.IPv4Address(host_ip)))
        except Exception:
            pass

        # 4. 인증서 생성 및 서명 (유효기간 5년)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1825))
            .add_extension(
                x509.SubjectAlternativeName(san_list),
                critical=False,
            )
            .sign(key, hashes.SHA256())
        )

        # 5. 파일 저장
        with open(key_path, "wb") as f:
            f.write(key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption(),
            ))

        with open(cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))

        return str(cert_path), str(key_path)

    except Exception as e:
        print(f"[SSL 생성 알림] 자체 서명 SSL 생성 건너뜀 (HTTP 모드로 실행): {e}")
        return None, None

