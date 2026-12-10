# Doxercord – Termux-versio

Helppokäyttöinen [Termux](https://termux.dev/)-versio
[boringthegod/doxcord](https://github.com/boringthegod/doxcord) -työkalusta.

Doxcord etsii Discord-palvelimilta jakolinkkejä, jotka vuotavat lähettäjän
identiteetin: esimerkiksi Instagramin `?igsh=`, TikTokin `vm.tiktok.com`,
ChatGPT- ja Claude-jakolinkit, GitHub-commitit ja 11 muuta alustaa. Löydetyt
linkit voi syöttää [sharetrace](https://github.com/soxoj/sharetrace)-työkaluun,
joka yrittää selvittää niistä oikean henkilöllisyyden.

> **Vastuuvapaus.** Tämä työkalu on tarkoitettu vain luvalliseen
> turvallisuustutkimukseen, koulutukseen ja omien tiliesi tarkistamiseen.
> Toisten ihmisten seuraaminen ilman lupaa voi rikkoa Discordin käyttöehtoja
> ja yksityisyyslainsäädäntöä. Käytä vastuullisesti.

> **Itsetarkistus.** Jos haluat vain tarkistaa, mitä omat viestisi
> paljastavat, käytä erillistä `selfaudit.py`-työkalua (ks.
> [SELFAUDIT.md](SELFAUDIT.md)). Se lukee vain oman datavientisi eikä hae
> muita ihmisiä. `--username` tekee tarkistuslistan omista profiileista;
> sekään ei hae tietoja.

## Mikä tässä on helpompaa kuin alkuperäisessä?

- **Interaktiivinen valikko** – ei tarvitse muistaa komentorivivaihtoehtoja.
- **Ensimmäinen käynnistys opastaa** – token kysytään heti, kun työkalun
  avaa ensimmäisen kerran.
- **Siisti HTML-raportti** – avautuu puhelimen selaimessa, linkit ovat
  napautettavia ja sivut voi avata ja sulkea. Tekstiraportti säilyy
  edelleen.
- **Raporttiselain** – valikon “Open a report” näyttää viimeisimmät
  raportit ja avaa valitsemasi.
- **`doxcord --doctor`** – tarkistaa Pythonin, riippuvuudet, tokenin,
  oikeudet ja tallennuskansion yhdellä komennolla.
- **Tokenin tallennus** – syötä kerran, tallennetaan vain tälle laitteelle
  (`~/.config/doxcord/config.json`, oikeudet `0600`).
- **Valmis asennus** – `bash install.sh` hoitaa Pythonin, kääntäjät ja
  virtuaaliympäristön. Ääni-/voice-riippuvuuksia (PyNaCl, davey) ei asenneta,
  koska niitä ei tarvita skannaukseen.
- **Aikaleimatut raportit** automaattisesti oikeaan kansioon, ei
  ylikirjoituksia.
- **`--sites` ja `--delay`** – skannaa vain haluamasi alustat ja pidä
  Discordin rate limit kurissa.
- **`--urls`** – kirjoittaa valmiin listan sharetracea varten.
- **Wake lock** – Termux ei nukahda kesken pitkän skannauksen.
- **Siisti lopetus ja selkeät virheilmoitukset** – ei `os.kill`-temppuja.

## Asennus Termuxissa

Asenna Termux **F-Droidista** (Play-kaupan versio on vanhentunut). Avaa Termux
ja aja:

```bash
pkg update && pkg install git -y
git clone https://github.com/flepo-hack/Doxercord.git
cd Doxercord
bash install.sh
```

Asennus kestää ensimmäisellä kerralla muutaman minuutin, koska Python-paketit
käännetään puhelimessa. Sen jälkeen komento `doxcord` on käytettävissä.

Jos haluat raportit näkyviin tiedostosovelluksessa, aja kerran:

```bash
termux-setup-storage
```

## Ensimmäinen käyttö

```bash
doxcord --setup
```

Liitä Discord-token kysyttäessä. Se tallennetaan laitteellesi tiedostoon
`~/.config/doxcord/config.json`. Token saa myös ympäristömuuttujasta
`DISCORD_TOKEN` tai `--token`-valitsimella.

Tokenin voi hakea omasta Discord-selaimesta: avaa selaimen kehittäjätyökalut
(`Ctrl+Shift+I`) → **Network** → valitse mikä tahansa pyyntö → **Headers** →
kopioi `Authorization`-otsikon arvo. Älä koskaan jaa tokenia eteenpäin: se
antaa täyden pääsyn tiliisi.

## Käyttö

Helpoin tapa on valikko:

```bash
doxcord
```

Valikosta voit listata palvelimet, skannata yhden palvelimen tai kaikki
palvelimet sekä muuttaa asetuksia.

Komentoriviltä:

```bash
doxcord --setup                      # tallenna token ja asetukset
doxcord --doctor                     # tarkista asennus
doxcord                              # interaktiivinen valikko
doxcord -ls                          # listaa palvelimet ja ID:t
doxcord -ls --pick                   # valitse palvelin listalta ja skannaa
doxcord -gid 123456789012345678      # skannaa yksi palvelin
doxcord -all                         # skannaa kaikki palvelimesi
doxcord -all --limit 200             # kevyempi skannaus
doxcord -all --sites instagram,tiktok
doxcord -gid 123... --delay 2 --urls
```

Kaikki valitsimet:

```
-ls, --list-servers   Listaa palvelimet
-gid, --guild-id ID   Skannaa yksi palvelin
-all, --all           Skannaa kaikki palvelimet
-outfile POLKU        Raportin polku
--limit N             Viestejä per haku (oletus 999)
--delay S             Tauko hakujen välillä sekunteina (oletus 0)
--sites LISTA         Alustat pilkuin eroteltuna tai "all"
--token TOKEN         Discord-token
--urls                Kirjoita myös tasainen .urls.txt-lista
--no-html             Älä kirjoita HTML-raporttia
--setup               Tallenna token ja asetukset
--doctor              Tarkista asennus
--pick                Valitse palvelin --list-servers-listan jälkeen
```

## Tulokset

Raportti tallennetaan automaattisesti:

- `~/storage/shared/Download/doxcord/scan_YYYYMMDD_HHMMSS.html` (helppo lukea
  selaimessa) ja samanniminen `.txt`, jos `termux-setup-storage` on tehty
- muuten `~/doxcord-results/scan_YYYYMMDD_HHMMSS.html` ja `.txt`

HTML-raportissa on yhteenvetokortit, alustakohtaiset määrät sekä palvelin- ja
käyttäjäkohtaiset osiot, jotka voi avata ja sulkea. Jos haluat vain
tekstiraportin, lisää `--no-html`.

`--urls` kirjoittaa viereen `scan_....urls.txt`-tiedoston, jonka voi syöttää
sharetraceen:

```bash
pip install sharetrace-osint
sharetrace -i scan_20261209_174500.urls.txt -o results.csv
```

## Asetukset

Kaikki asetukset ovat tiedostossa `~/.config/doxcord/config.json`
(oikeudet `0600`). Voit muuttaa niitä valikosta (`doxcord` → Settings) tai
poistaa tiedoston, jolloin token ja asetukset nollautuvat.

Ympäristömuuttujat:

| Muuttuja | Merkitys |
| --- | --- |
| `DISCORD_TOKEN` | Token, ohittaa tallennetun tokenin |
| `DOXCORD_VENV` | Virtuaaliympäristön polku (oletus `~/.doxcord/venv`) |
| `XDG_CONFIG_HOME` | Asetuskansion juuri |

## Vianetsintä

**Jokin ei toimi?**
Aja ensin:

```bash
doxcord --doctor
```

Se kertoo suoraan, puuttuuko Python, `discord.py-self`, token, oikeudet vai
tallennuskansio.

**`No matching distribution found for curl_cffi`**
Termuxin Python on liian vanha. `discord.py-self` tarvitsee `curl_cffi`-paketin,
josta on Android-pyörä vain Pythonille 3.13+. Aja:

```bash
pkg upgrade && pkg install python
```

**`guild.search()` puuttuu**
Asenna uudempi `discord.py-self`:

```bash
~/.doxcord/venv/bin/pip install -U "discord.py-self>=2.1.0"
```

**`doxcord: command not found`**
Käynnistä asennus uudelleen (`bash install.sh`) tai aja `bash run.sh`.

**Discord palauttaa rate limit -virheitä**
Pienennä hakumäärää: `--limit 100 --delay 2` ja skannaa yksi palvelin
kerrallaan.

**Skannaus katkeaa, kun näyttö sammuu**
`run.sh` ja valikko käyttävät `termux-wake-lock`-lukkoa. Pidä Termux
etusivulla tai poista Termuxin akun optimointi käytöstä Androidin
asetuksista.

**`Permission denied` jaetussa kansiossa**
Aja `termux-setup-storage` ja hyväksy lupa.

## English quick start

Termux-friendly repackaging of
[boringthegod/doxcord](https://github.com/boringthegod/doxcord).

```bash
pkg install git -y
git clone https://github.com/flepo-hack/Doxercord.git
cd Doxercord
bash install.sh
doxcord --setup
doxcord
```

Run without arguments for an interactive menu, or use `-ls`, `-gid <id>`,
`-all`, `--sites`, `--delay` and `--urls` as described above. Reports go to
`~/storage/shared/Download/doxcord/` when shared storage is available, else
`~/doxcord-results/`.

## Kiitokset

- [boringthegod/doxcord](https://github.com/boringthegod/doxcord) – alkuperäinen työkalu
- [dolfies/discord.py-self](https://github.com/dolfies/discord.py-self) – Discord-kirjasto
- [Textualize/rich](https://github.com/Textualize/rich) – pääte-Käyttöliittymä
- [soxoj/sharetrace](https://github.com/soxoj/sharetrace) – linkkien tunnistus