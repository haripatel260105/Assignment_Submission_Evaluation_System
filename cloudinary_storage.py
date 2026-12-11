
import os
import time
import uuid

import cloudinary
import cloudinary.uploader
from cloudinary.utils import private_download_url
from werkzeug.utils import secure_filename


CLOUDINARY_FOLDER = "assignmenthub"


def configure_cloudinary():
    """Configure Cloudinary using environment variables."""

    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME")
    api_key = os.getenv("CLOUDINARY_API_KEY")
    api_secret = os.getenv("CLOUDINARY_API_SECRET")

    if not all([cloud_name, api_key, api_secret]):
        raise RuntimeError(
            "Cloudinary environment variables are missing."
        )

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True
    )


def upload_to_cloudinary(uploaded_file, folder):
    """Upload a document as a private authenticated raw asset."""

    if folder not in {"assignments", "submissions"}:
        raise ValueError("Invalid Cloudinary storage folder.")

    original_name = secure_filename(uploaded_file.filename or "")

    if not original_name or "." not in original_name:
        raise ValueError("Invalid uploaded filename.")

    configure_cloudinary()

    public_id = (
        f"{CLOUDINARY_FOLDER}/{folder}/"
        f"{uuid.uuid4().hex}_{original_name}"
    )

    result = cloudinary.uploader.upload(
    uploaded_file,
    resource_type="raw",
    type="authenticated",
    public_id=public_id,
    asset_folder=f"{CLOUDINARY_FOLDER}/{folder}",
    overwrite=False,
    unique_filename=False
)

    return result["public_id"]


def is_cloudinary_file(file_reference):
    """Identify files stored in the AssignmentHub Cloudinary folders."""

    return bool(
        file_reference
        and file_reference.startswith(
            f"{CLOUDINARY_FOLDER}/"
        )
    )


def delete_cloudinary_file(public_id):
    """Delete an authenticated Cloudinary document."""

    if not is_cloudinary_file(public_id):
        return

    configure_cloudinary()

    return cloudinary.uploader.destroy(
        public_id,
        resource_type="raw",
        type="authenticated",
        invalidate=True
    )


def get_cloudinary_download_url(public_id):
    """Generate a temporary signed download URL."""

    if not is_cloudinary_file(public_id):
        raise ValueError("Invalid Cloudinary file reference.")

    if "." not in public_id:
        raise ValueError("Cloudinary file extension is missing.")

    extension = public_id.rsplit(".", 1)[-1].lower()

    configure_cloudinary()

    return private_download_url(
        public_id,
        extension,
        resource_type="raw",
        type="authenticated",
        expires_at=int(time.time()) + 300,
        attachment=True
    )