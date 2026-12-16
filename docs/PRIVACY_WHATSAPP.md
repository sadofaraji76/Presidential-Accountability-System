# Faragha ya njia ya WhatsApp

**WhatsApp ni njia ya kutotumia akaunti ya PAS, si njia ya kutojulikana.**

- Meta hupeleka namba ya mtumaji kwenye webhook yetu, na Meta yenyewe huiona.
- Kwa mwananchi anayehitaji usiri kamili: atumie njia ya wavuti isiyochukua namba.

## Kinachotokea kwa namba kwenye PAS
- Namba halisi huhifadhiwa **mahali pamoja tu**: vault iliyosimbwa (Fernet). Malalamiko na ripoti za dharura hubeba kitambulisho cha vault (`PAS-V-...`), si namba.
- Mnyororo wa ukaguzi (hash-chain) hauwezi kufutwa. Kwa hiyo hubeba kitambulisho bandia (`p-xxxxxxxxxxxx`) kinachotokana na namba kwa HMAC na funguo ya siri. Hakirudishi namba bila funguo.
- Logi za programu hazandiki namba wala maandishi ya ujumbe.

## Tusichofanya
- Hatuuzi wala kushiriki namba na taasisi inayolalamikiwa.
- Hatudai kuwa WhatsApp haitambulishi mtumaji.

## Kazi zilizobaki
- [ ] Weka `VAULT_ENCRYPTION_KEY` yake (isiwe ile inayotokana na `JWT_SECRET`) kabla ya uzalishaji.
- [ ] Sera ya muda wa kufuta maingizo ya vault.
- [ ] Njia ya wavuti isiyochukua namba (kamili).
- [ ] Data ya demo iliyoandikwa kabla ya marekebisho haya inaweza kuwa na namba kwenye mnyororo wa ukaguzi. Anza hifadhidata mpya kwa uzalishaji.
