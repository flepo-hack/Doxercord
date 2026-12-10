# selfaudit – tarkista oma jalanjälkesi

`selfaudit.py` on erillinen, defensiivinen työkalu. Se auttaa sinua
löytämään **omasta dataviennistäsi** ne tiedot, jotka voivat paljastaa
sinut, ja korjaamaan ne.

## Mitä se tekee

- Lukee vain ne tiedostot, jotka annat sille (`--data`).
- Etsii identiteetin vuotavia jakolinkkejä (Instagram `?igsh=`, TikTok,
  Facebook `?mibextid=`, ChatGPT/Claude-jakolinkit, Pinterest, Suno,
  Telegram, SharePointin `personal`-polut, Substack, Notion, Google
  Docs/Drive, GitHub/GitLab-commitit, LinkedIn, Hugging Face).
- Etsii sähköpostit, puhelinnumerot, IPv4-osoitteet ja mahdolliset
  osoitetiedot.
- Kirjoittaa tekstiraportin ja selaimessa avautuvan HTML-raportin.

## Mitä se ei tee

- Ei kirjaudu Discordiin eikä käytä tokenia.
- Ei tee verkkohakuja.
- Ei ota käyttäjänimeä eikä etsi ketään muuta.
- Ei tuota listaa sharetracea tai muuta identiteetin selvitystä varten.

Työkalu toimii siis vain dataan, jonka olet itse vienyt omasta tilistäsi.
Siksi sitä ei voi kääntää toisten ihmisten tarkkailuun.

## Käyttö

```bash
# 1. Pyydä oma datavienti
#    Discord: Settings -> Privacy & Safety -> Request your data
#    Instagram: Accounts Center -> Your information and permissions ->
#               Download your information
#    TikTok: Settings -> Account -> Download your data
#    Google: https://takeout.google.com/
#    X: Settings -> Your account -> Download an archive

# 2. Aja tarkistus vientikansiolle
python3 selfaudit.py --data ~/Downloads/discord_data

# 3. Raportit
#    ~/selfaudit-results/selfaudit_YYYYMMDD_HHMMSS.txt
#    ~/selfaudit-results/selfaudit_YYYYMMDD_HHMMSS.html

# Tarkistuslista ilman skannausta
python3 selfaudit.py --guide
```

Termuxissa raportit menevät `~/storage/shared/Download/selfaudit/`, jos
jaettu tallennustila on käytössä.

Valitsimet:

```
--data POLKU       Oman dataviennin tiedosto tai kansio
--outdir POLKU     Raporttien kansio
--no-html          Vain tekstiraportti
--max-file-mb N    Ohita tätä suuremmat tiedostot (oletus 25)
--guide            Näytä tarkistuslista
--version          Versio
```

## Korjaamisen tarkistuslista

1. Poista tai muokkaa viestit, joissa on jakolinkki tai henkilötieto.
2. Poista vanhat profiilit ja postaukset, joita et enää tarvitse.
3. Kiristä profiilien yksityisyysasetukset.
4. Tarkista, mitä Google ja muut hakukoneet näyttävät nimelläsi.
5. Tarkista, onko sähköpostisi tai puhelinnumerosi vuotanut.
6. Poista raportti, kun olet valmis.

Ilmaisia tarkistuspalveluita:

- Google Results about you: <https://myaccount.google.com/results-about-you>
- Have I Been Pwned: <https://haveibeenpwned.com/>
- Firefox Monitor: <https://monitor.mozilla.org/>
- Google Security Checkup: <https://myaccount.google.com/security-checkup>
- Discordin tietosuojaohje: <https://support.discord.com/hc/en-us>

## Testit

```bash
python3 tests/test_selfaudit.py -v
```
