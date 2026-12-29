# podcheck

Komandinės eilutės įrankis, kuris patikrina, ar PNG ir JPG paveikslėliai tinka
spaudai (print-on-demand), ir gali išsaugoti paruoštas kopijas. Originalų nekeičia.

## Greitas startas

Reikia [Python 3.9+](https://www.python.org/downloads/). Terminale atsidaryk
projekto aplanką ir paleisk:

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install .
podcheck examples
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install .
.venv\Scripts\podcheck examples
```

Kitą kartą macOS / Linux terminale pirmiausia vėl paleisk `source .venv/bin/activate`.
Windows sistemoje toliau pateiktuose pavyzdžiuose vietoj `podcheck` rašyk
`.venv\Scripts\podcheck`.

Rezultatas:

```text
[TINKA]      geras.png
    4500x5400 px | 300 DPI | PNG | alfa kanalas: yra
    Kokybiška spauda (300 DPI): iki 38.1 x 45.7 cm
    - Visi reikalavimai atitikti.

[ĮSPĖJIMAS]  mazas-dpi.jpg
    2400x3000 px | 72 DPI | JPEG | alfa kanalas: nėra
    Kokybiška spauda (300 DPI): iki 20.3 x 25.4 cm
    - DPI per mažas: 72, reikia bent 300.

[NETINKA]    per-mazas.png
    400x400 px | DPI nenurodytas | PNG | alfa kanalas: nėra
    Kokybiška spauda (300 DPI): iki 3.4 x 3.4 cm
    - Per mažas: trumpoji kraštinė 400 px, reikia bent 1000 px.
    - Faile nenurodytas DPI (reikia 300).

------------------------------------------------
Iš viso: 3 | TINKA: 1 | ĮSPĖJIMAS: 1 | NETINKA: 1
```

## Naudojimas

```bash
# Vienas failas
podcheck dizainas.png

# Aplankas kartu su poaplankiais
podcheck dizainai -r

# Ar tinka konkrečiam dydžiui (pikseliais arba centimetrais)
podcheck dizainas.png --size 4500x5400
podcheck plakatas.jpg --size 30x40cm

# Marškinėliams: būtinas permatomas fonas
podcheck dizainas.png --size 4500x5400 --require-alpha

# Išsaugoti paruoštas kopijas į aplanką „paruosta“
podcheck dizainai -r --size 4500x5400 --fix

# Išsaugoti į pasirinktą aplanką
podcheck dizainai --size 4500x5400 --output spaudai
```

| Parinktis | Ką daro |
|---|---|
| `-r`, `--recursive` | tikrina ir poaplankius |
| `-s`, `--size` | norimas dydis: `4500x5400`, `30x40cm`, `300x400mm`, `12x16in` |
| `--dpi` | reikalaujamas DPI (numatyta 300) |
| `--min-side` | mažiausia trumpoji kraštinė, kai nėra `--size` (numatyta 1000 px) |
| `--require-alpha` | be permatomo fono – NETINKA |
| `--fix` | išsaugo kopijas į `paruosta` |
| `-o`, `--output` | išsaugo kopijas į nurodytą aplanką |
| `--allow-low-quality` | ruošia ir per mažos raiškos failus |
| `--overwrite` | perrašo jau esančias kopijas |

## Ką reiškia rezultatai

| Būsena | Kada |
|---|---|
| **TINKA** | visi reikalavimai atitikti |
| **ĮSPĖJIMAS** | DPI nenurodytas arba per mažas, vaizdą reikėtų didinti iki 2 kartų, nesutampa proporcijos arba failo plėtinys |
| **NETINKA** | failas sugadintas, per mažas (reikėtų didinti daugiau nei 2 kartus) arba nėra privalomo permatomo fono |

Alfa kanalas visada parodomas, bet be `--require-alpha` jo nebuvimas nėra klaida,
nes, pavyzdžiui, plakatams jo nereikia.

Išėjimo kodai: `0` – netinkamų nėra, `1` – yra NETINKA, `2` – neteisinga komanda
arba nerasta failų.

## Kaip veikia `--fix`

- Su `--size` visas vaizdas telpa į nurodytą dydį: nekarpomas ir neiškraipomas.
  Likę kraštai PNG faile permatomi, JPG faile balti.
- Be `--size` pikselių skaičius nesikeičia, tik įrašomas DPI.
- Jau tinkami failai nukopijuojami be pakeitimų.
- Spalvų profilis išlieka (išskyrus pilkų tonų PNG, kai keičiamas dydis), o kiti
  metaduomenys, pvz., GPS vieta, perrašytose kopijose pašalinami.

> **DPI įrašas pats kokybės nepagerina.** Svarbiausia yra pikselių skaičius:
> 30x40 cm spaudai 300 DPI reikia 3543x4724 px. Didinant mažą vaizdą naujų
> detalių neatsiranda, todėl vertink originalo, o ne padidintos kopijos patikrą.

## Failų struktūra

```text
podcheck/
├── README.md
├── LICENSE
├── pyproject.toml        diegimo nustatymai
├── examples/             trys bandomieji paveikslėliai
├── src/podcheck/
│   ├── cli.py            komandos ir suvestinė
│   ├── checker.py        patikros taisyklės
│   ├── fixer.py          kopijų paruošimas
│   └── __main__.py       paleidimas per python -m podcheck
└── tests/
    └── test_podcheck.py
```

## Kūrėjams

```bash
pip install -e ".[dev]"
python -m pytest
```

## Licencija

[MIT](LICENSE)
