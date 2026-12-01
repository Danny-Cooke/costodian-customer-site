# The converter: turns a file the portal cannot read into one it can.
#
#   .doc .rtf .odt        -> .docx      LibreOffice
#   .xls .ods             -> .pdf       LibreOffice
#   .ppt .pptx .odp       -> .pdf       LibreOffice
#   .heic .heif           -> .jpg       libheif
#
# Built once, centrally; run as a Lambda function in each customer's own
# account. It holds no customer data and no credentials. At run time it is
# given one address to fetch from and one to store to, and nothing else.
#
# Debian, not the Lambda base image: LibreOffice is packaged for Debian and
# not for Amazon Linux. The Lambda runtime interface client is added so that
# the same image runs as a function.
FROM python:3.12-slim-bookworm

# Only what converting needs. No Java (LibreOffice's database and some wizards
# want it; converting documents does not), no desktop, no recommended extras.
# The fonts cover Latin with Polish and Baltic letters, Cyrillic and Greek, so
# that a converted page is not a page of empty boxes.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui \
      libheif-examples \
      fonts-liberation2 fonts-dejavu-core fonts-noto-core \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir awslambdaric==3.0.2

# Runs as nobody in particular, and writes only to /tmp.
WORKDIR /var/task
COPY app.py .
USER 65534:65534
ENV HOME=/tmp

ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["app.handler"]
