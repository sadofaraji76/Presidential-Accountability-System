# WhatsApp ya Meta — mwongozo wa kuunganisha

Namba ya huduma: **+255693546400** (inawekwa kwenye `WHATSAPP_BUSINESS_NUMBER`).

## Mambo ya kujua kuhusu namba
- Meta WhatsApp Cloud API inahitaji namba iliyosajiliwa kwenye **WhatsApp Business Platform** (Meta Business Manager → WhatsApp Manager → Add phone number). Namba hiyo kwa kawaida haitumiki wakati huo huo kwenye programu ya kawaida ya WhatsApp; fuata maelekezo ya Meta ya uhamisho/uthibitisho kwa OTP. Hatua hizo zinafanywa na wewe kwenye akaunti ya Meta, si kwenye msimbo.
- Kabla ya hapo, Meta inatoa **namba ya majaribio** bure: itumie kujaribu mfumo.

## Hatua
1. developers.facebook.com → Create App (aina Business) → ongeza bidhaa **WhatsApp**.
2. Nakili: **Phone number ID**, **App Secret** (App settings → Basic), na **Access token** ya kudumu (System User token).
3. Kwenye Render weka: `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_ACCESS_TOKEN`. `WHATSAPP_VERIFY_TOKEN` inatengenezwa na Render; ionyeshe kwenye dashboard na uinakili.
4. Meta → WhatsApp → Configuration → Webhook:
   - Callback URL: `https://<jina-la-huduma>.onrender.com/api/v1/channels/whatsapp/meta`
   - Verify token: ile ya hatua 3. Bonyeza Verify and save.
   - Subscribe kwenye field `messages`.
5. Tuma ujumbe kutoka simu yako kwenda namba ya huduma: `MTU hakuna maji tangu jana`.

## Muundo wa ujumbe wa mwananchi
`<MSIMBO WA KIJIJI> <tatizo>` — mfano `MTU hakuna maji`. Msimbo ni `code` ya kijiji kwenye mfumo (na `VIL-` ni hiari), au jina la kijiji likiwa halijirudii. Neno **DHARURA** (au mafuriko, moto, ajali…) linaelekezwa kama dharura.

## Kiungo cha bango (QR)
`https://wa.me/255693546400?text=MTU%20` (badilisha MTU kwa msimbo wa kijiji husika).

## Usalama
Kila ujumbe unathibitishwa kwa `X-Hub-Signature-256`; ujumbe unaorudiwa na Meta hauingizwi mara mbili; hakuna maandishi wala namba kwenye logi.

## Siri za Render (tengeneza kabla ya kuanza)
- `VAULT_ENCRYPTION_KEY`: `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"` (hifadhi nakala salama; ukiipoteza data ya siri ya wananchi haisomeki).
- `PAS_ADMIN_PHONE` na `PAS_ADMIN_PASSWORD` (herufi 12+): zinaunda msimamizi wa kwanza mara moja tu.
