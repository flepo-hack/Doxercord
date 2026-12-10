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
- Etsii profiililinkit (Instagram, TikTok, X, GitHub, GitLab, Reddit,
  YouTube, Twitch, Steam, Telegram, Snapchat, LinkedIn, Discord) ja
  `@käyttäjänimet`.
- Etsii sähköpostit, puhelinnumerot, IPv4-osoitteet, mahdolliset
  osoitetiedot, nimet, syntymäpäivät, sijaintivihjeet, työ-/koulutiedot ja
  kryptolompakot.
- Kokoaa yhteenvedon siitä, mitä data paljastaa (yhteystiedot, tilit,
  sijainti, elämän tiedot, tekniset tunnisteet, jakolinkit) ja
  prioriteetin (korkea, keskitaso, matala).
- Kirjoittaa tekstiraportin ja selaimessa avautuvan HTML-raportin.

## OWN-vahvistus

Ennen kuin työkalu lukee oman dataviennin, se pyytää vahvistuksen:

```
Kirjoita OWN vahvistaaksesi, että data on sinun:
```

Vahvistus on muistutus siitä, että työkalu on tarkoitettu vain omaan
dataan. Se ei ole tekninen suoja, vaan osa käyttöehtoja. Automaatiossa
voit ohittaa kyselyn `--own`-valitsimella.

## Käyttäjänimen tarkistuslista

Jos haluat tarkistaa oman käyttäjänimesi, voit tehdä siitä
tarkistuslistan:

```bash
python3 selfaudit.py --username sinunkayttajanimesi
```

Työkalu ei hae sivuja eikä tarkista, onko tili olemassa. Se vain rakentaa
linkit yleisimpiin profiileihin, jotka avaat itse. Näin näet, mitä kuka
tahansa näkee kirjautumatta.

Termuxissa linkkien kopioiminen on hankalaa, joten avaa HTML-raportti
selaimessa:

```bash
python3 selfaudit.py --username sinunkayttajanimesi --open
```

Selaimessa linkit ovat napautettavia.

## Kattava tarkistus ilman linkkien avaamista

Linkkien avaaminen käsin on hidasta. Automaattisen katsauksen saat, kun
pyydät dataviennin jokaisesta palvelusta ja laitat ne samaan kansioon:

- Discord: Settings -> Privacy & Safety -> Request your data
- Instagram: Accounts Center -> Your information and permissions ->
  Download your information
- TikTok: Settings -> Account -> Download your data
- Google: <https://takeout.google.com/>
- X: Settings -> Your account -> Download an archive

Vientejä ei tarvitse purkaa. Laita ZIP-tiedostot Lataukset-kansioon ja
aja:

```bash
python3 selfaudit.py --quick --open
```

Tai osoita suoraan vientiin:

```bash
python3 selfaudit.py --data ~/Downloads/discord_data.zip --open
```

Työkalu lukee myös ZIP-tiedostot suoraan. Ei 40 sovellusta, ei kansioiden
järjestelyä: riittää, että vienti on ladattu.

Työkalu käy kaikki tiedostot läpi ja listaa omista viesteistäsi ja
profiileistasi löytyvät tiedot. Raportti näyttää myös prioriteetin:
korkean tason löydöt (sähköposti, puhelin, osoite, nimi) kannattaa
korjata ensin.

## Mitä se ei tee

- Ei kirjaudu Discordiin eikä käytä tokenia.
- Ei tee verkkohakuja.
- Ei hae profiileja käyttäjänimellä eikä tarkista, onko tili olemassa.
- Ei vaadi rootia eikä erillisiä asennuksia; pelkkä `python3` riittää.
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
#    Työkalu kysyy OWN-vahvistuksen.
python3 selfaudit.py --data ~/Downloads/discord_data

# 3. Raportit
#    ~/selfaudit-results/selfaudit_YYYYMMDD_HHMMSS.txt
#    ~/selfaudit-results/selfaudit_YYYYMMDD_HHMMSS.html

# Kokeile ilman omaa dataa
python3 selfaudit.py --demo
python3 selfaudit.py --text "maili minun@example.fi"

# Tarkistuslista ilman skannausta
python3 selfaudit.py --guide
```

Termuxissa raportit menevät `~/storage/shared/Download/selfaudit/`, jos
jaettu tallennustila on käytössä. Voit ajaa työkalun myös ilman
virtuaaliympäristöä:

```bash
./selfaudit.sh --demo
```

Valitsimet:

```
--data POLKU       Oman dataviennin tiedosto tai kansio (myös .zip)
--quick            Skannaa Lataukset-kansio
--username NIMI    Tarkistuslista omalle käyttäjänimelle (ei hae tietoja)
--own              Vahvista, että data on sinun (ohittaa OWN-kyselyn)
--demo             Aja mukana tulevalla esimerkkidatalla
--text TEKSTI      Skannaa yksi tekstipätkä
--outdir POLKU     Raporttien kansio
--no-html          Vain tekstiraportti
--open             Avaa HTML-raportti selaimessa
--max-file-mb N    Ohita tätä suuremmat tiedostot (oletus 100)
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
