# Publishing and data handling

Manual posting needs no API credential. Connected posting uses the documented Zernio v2 publishing API. Connect TikTok through Zernio, create a posting-capable API key, paste it into the app's masked key field and select the account.

Closing the app or choosing Disconnect clears the in-memory connection. Revoke the remote key through the provider dashboard if necessary. The app never asks for a TikTok password, browser cookie, YouTube API key or AI key.

## Delivery lifecycle

```mermaid
stateDiagram-v2
    [*] --> Ready
    Ready --> Uploading: Review and approve
    Uploading --> Ready: Stop or upload fails
    Uploading --> Submitting: Upload verified and request saved
    Submitting --> Pending: Post ID returned
    Submitting --> Pending: Lost response
    Submitting --> Ready: Explicit provider refusal
    Pending --> Posted: Destination reports published
    Pending --> Pending: Timeout, deferral or stop
    Pending --> Ready: Confirmed failure or cancellation
    Posted --> [*]
```

Zernio provides a signed storage upload URL. The bearer key is sent to the Zernio API host only. The uploader checks the local file, streams its bytes, completes the upload and submits a post for the selected TikTok destination. The unique request reference is stored before submission and the account-specific state is checked before moving on.

If a response is lost, **Check status** looks up the saved request. If the publication is deferred, the queue pauses. Stop halts additional parts and cannot withdraw a request already accepted. Avoid resetting a pending part unless you have confirmed it is neither queued nor live.

## Data sent over the network

| Action | Recipient | Data |
| --- | --- | --- |
| Local rendering | None | Local input, output and metadata stay on disk |
| Link acquisition | YouTube | Entered video link and normal network request data |
| Load accounts / check limits | Zernio | API credential and account request |
| Approve direct publishing | Zernio and media storage | Selected MP4, generated filename, size, caption, options, destination and request reference |
| Check status | Zernio | Account and request or post identifier |
| Manual publishing | TikTok via user browser | Media and text submitted manually |

Zernio supplies a media URL accessible to anyone with that link. The provider's storage practices are governed by its service terms. A private audience selection does not make the uploaded media URL private. Confirm that you have permission to share the selected video and audio with the provider.

No media is sent to Zernio while you simply render. The service is optional. The app does not spoof geographic location, reward eligibility or a platform identity.

## External references

- [Zernio API quickstart](https://docs.zernio.com/quickstart)
- [Media uploads](https://docs.zernio.com/guides/media-uploads)
- [TikTok post options and limits](https://docs.zernio.com/platforms/tiktok/posts)
- [TikTok content sharing guidelines](https://developers.tiktok.com/doc/content-sharing-guidelines/)
- [Zernio pricing](https://zernio.com/pricing)

Platform and plan limits can change. Use manual TikTok Studio when a connected account does not have the desired posting option. A successful publication alone does not establish rewards eligibility.

Tests simulate the service at the HTTP boundary with fictional account identifiers. Never supply real credentials or private media to the test suite.
