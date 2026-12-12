# Privacy Policy

**Project:** Image-to-PBR Texture Generator
**Effective date:** December 12, 2026
**Contact:** privacy@example.com *(placeholder; replace before launch)*

This policy explains what happens to images uploaded to Image-to-PBR. It is written for the
v1 product described in `docs/PRD.md`. It is a short, plain-language policy, not legal advice.

## 1. Summary

- Uploaded images are processed **in memory or temporary storage**.
- Images and results are **deleted within 1 hour**.
- Images are **never used for training** without explicit opt-in.
- There are **no third-party trackers**.
- There are **no accounts**.

## 2. Images you upload

When you upload a photo, the service:

1. Decodes it (applying EXIF orientation) and validates type and size.
2. Holds it in memory or temporary storage while the model runs.
3. Produces the five PBR maps and a preview.
4. Deletes the uploaded image and the results **within 1 hour**, or sooner when the job or
   session ends.

We do not keep a library of your uploads. We do not sell them. We do not share them with
third parties for advertising.

## 3. Training

Uploaded images are **not used to train or fine-tune the model** unless you explicitly opt in
(for example, through a future consent flow for sharing material captures). Without that
opt-in, uploads only pass through the inference pipeline.

## 4. Generated results

The five maps, the relit preview and the ZIP are derived from your image and are subject to
the same 1-hour retention. Download anything you want to keep before it expires. Browser
session history, if enabled, is stored locally in your browser and can be cleared there.

## 5. Logs

We log operational metadata such as request latency, queue depth, error rates and model
version. **Image content is not written to logs.** Log records are kept only as long as
needed to operate and secure the service.

## 6. Trackers and cookies

- No third-party advertising trackers.
- No cross-site tracking.
- No account cookies, because there are no accounts.
- The web app may use local browser storage for preferences and session history. That data
  stays on your device.

## 7. Accounts

Image-to-PBR requires no account, email address or password. If a future version adds
optional accounts, this policy will be updated before that feature ships.

## 8. Security

Uploads are validated by file type and size limits, and no uploaded content is executed.
Temporary files are removed on the 1-hour schedule described above. No system is perfectly
secure, so do not upload content you would not want briefly processed by a server.

## 9. Sensitive content

The tool is meant for photos of surfaces. Please avoid uploading images of people, documents,
or other sensitive personal content. Short retention limits exposure but does not make such
uploads appropriate.

## 10. Children

The service is not directed at children under 13, and we do not knowingly collect personal
information from them. Because there are no accounts and uploads are deleted within an hour,
there is no persistent profile of any user.

## 11. International processing

If the hosted service runs on infrastructure in other regions, uploads may be processed
there. Regardless of region, the retention and no-training rules in this policy apply.

## 12. Dataset and model privacy

The model is trained on MatSynth, a public material dataset, not on user photos. MatSynth
materials are CC0/CC-BY; attribution is documented in `docs/ATTRIBUTION.md`. The model does
not contain a database of uploaded images.

## 13. Your choices

- Do not upload images you cannot share with the service, even briefly.
- Download results before the 1-hour retention window ends.
- Clear local browser storage to remove session history on your device.
- Contact us with questions or deletion requests at the address above.

## 14. Changes

We may update this policy when the product changes. The effective date at the top of this
document will change, and material changes will be called out in the release notes.
