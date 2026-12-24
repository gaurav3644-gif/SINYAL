"""English presentation copy for the Methods page.

The Indonesian rule definitions remain the source of truth for calculations. This
module only changes the text rendered when the visitor chooses English.
"""

SECTOR = {"manusia": "Human", "hewan": "Animal", "lingkungan": "Environment", "skor": "Score",
          "Manusia": "Human", "Hewan": "Animal", "Lingkungan": "Environment"}
STATUS = {"resmi": "Official", "adaptasi": "Adapted", "rancangan": "SINYAL design"}
TYPE = {"kewaspadaan": "Alert", "indikasi_klb": "Indication of reference criteria",
        "statistik": "SINYAL statistical signal (experimental)", "penyerta": "Supporting context signal",
        "komposit": "Composite (number of signaling sectors)"}


def rule_copy(t):
    w = t.JENDELA_HEWAN_MINGGU
    c = t.MIN_KASUS
    return {
        "M1": ("Above the local seasonal baseline",
               f"ILI or SARI cases from one source exceed the mean plus {t.Z_MANUSIA:g} standard deviations for the same week ±{t.JENDELA_MUSIM} weeks in prior years (up to {t.MAKS_TAHUN_HISTORIS} years; at least {t.MIN_TAHUN_HISTORIS} years and {t.MIN_TITIK_HISTORIS} observations), with at least {c} cases.",
               "Designed by SINYAL. This threshold is not in the SKDR guidance, which compares with earlier periods.",
               "The mean plus 2 SD threshold has not been validated against real events or reviewed by an epidemiologist."),
        "M2": ("Above the recent four-week average",
               f"Used when seasonal history is insufficient: cases exceed {t.FAKTOR_TREN:g} times the preceding four-week average (more than a 50% rise; at least three of four weeks reported), with at least {c} cases.",
               "Designed by SINYAL. Similar to the SKDR idea of an increase over the previous period, but uses 1.5 times rather than 2 times.",
               "Temporary fallback for areas with too little history. Rules M3 and M4 add guidance-based criteria."),
        "M3": ("SARI doubles from the previous week",
               f"Sentinel SARI cases are at least twice the prior week's reported, nonzero count, and total at least {c}. This applies to SARI, not ILI.",
               "Ministry of Health SKDR guidance, Annex 3, Figure 5, code D (pneumonia): a twofold rise from the previous period; applied here to consecutive weeks.",
               "Adapted from a pneumonia rule for a different SARI sentinel dataset. Small counts can easily double, so a minimum count applies. Can be disabled with ATURAN_TAMBAHAN_SKDR=0."),
        "M4": ("Increase for three consecutive weeks",
               f"ILI or SARI sentinel cases rise in each of three successive weeks (four reported weeks), with at least {c} cases in the latest week.",
               "Ministry of Health Regulation 1501/2010, criterion b: a continuous rise in illness over three consecutive periods.",
               "Adapted and less strict than the original outbreak criterion. SINYAL only flags this for review; it does not declare an outbreak. Can be disabled with ATURAN_TAMBAHAN_SKDR=0."),
        "H1": ("Sudden animal deaths, not laboratory-confirmed",
               f"At least {t.MIN_MATI_MENDADAK} sudden animal death, or a positive laboratory result without a named disease, is reported in the district or a neighbor within ±{w} weeks.",
               "Designed by SINYAL. No numerical sudden-death threshold was found in the reviewed WOAH or SKDR documents.",
               "Not laboratory-confirmed, so this is only a statistical signal. Official HPAI or zoonosis surveillance guidance is needed to define suspected cases and thresholds."),
        "H2": ("Confirmed animal disease event in a monthly situation report",
               f"A confirmed event of a configured relevant disease (HPAI by default) in month B signals for each ISO week overlapping that month, plus a ±{w}-week window. Other diseases are shown as information only.",
               "WOAH Terrestrial Code, Articles 10.4.1 and 1.1.2, on HPAI occurrence and reporting agent detection; Ministry of Agriculture iSIKHNAS situation reports supply the data.",
               "Adapted: the situation report's 'confirmed' event is treated as a WOAH occurrence, pending confirmation of its definition. The exact date is unknown because reporting is monthly."),
        "H3": ("Laboratory-confirmed HPAI agent in poultry",
               f"At least one positive test for a configured relevant disease (HPAI by default) in weekly animal data, in the district or a neighbor within ±{w} weeks.",
               "WOAH Terrestrial Code, Articles 10.4.1 and 1.1.2, on HPAI occurrence, 14-day flock incubation and reporting agent detection.",
               "Only applies when a relevant disease is named. An unnamed positive result remains an H1 statistical signal. The neighboring-area rule itself is not from the cited standard."),
        "L1": ("Unusual rainfall or temperature",
               f"The value differs from that area's own history by more than {t.Z_LINGKUNGAN:g} standard deviations for the same week ±{t.JENDELA_MUSIM} weeks in prior years (at least {t.MIN_TITIK_LINGKUNGAN} observations; fallback: three years of history).",
               "Designed by SINYAL. No official disease-related climate anomaly threshold was found in the reviewed documents.",
               "Uses an ordinary z-score on weekly data, not the Standardized Precipitation Index. It provides context, not evidence of disease; disease-specific climate links have not been modeled."),
        "S1": ("Signaling sectors: number of sectors with a signal",
               "Count of human, animal and environment sectors with at least one signal for a district and week (0 to 3). Two sectors require review; three are a priority.",
               "Designed by SINYAL for cross-sector triangulation; not a Ministry of Health classification.",
               "A screening aid, not an outbreak declaration. Analysts and surveillance teams make the final decision."),
    }


REFERENCE = {
    "R2": ("ILI case definition", "Fever of at least 38°C and a cough starting fewer than 10 days ago. The ILI threshold in the PDF could not be read.",
           "Ministry of Health SKDR guidance, Annex 3, Figure 5, code Y.", "The PDF threshold must be checked before applying the twofold-rise rule (M3) to ILI; currently M3 applies only to SARI."),
    "R3": ("One suspected bird flu case", "One suspected case is an alert: ILI with exposure to sick or suddenly dead poultry or poultry products, or leukopenia, or pneumonia within the previous seven days.",
           "Ministry of Health SKDR guidance, Annex 3, Figure 5, code J.", "Requires individual case and exposure history; SINYAL uses aggregate data only."),
    "R5": ("Case fatality ratio rises by at least 50%", "Case fatality rises by at least 50% compared with the previous equivalent period.",
           "Ministry of Health Regulation 1501/2010, criterion f.", "Requires case-death data, which the current sources do not provide."),
    "R6": ("Cluster of unusual illness", "At least two cases or deaths with similar symptoms in one community or village within seven days, outside another disease definition.",
           "Ministry of Health SKDR guidance, Annex 3, Figure 5, code T.", "Requires a field-reported cluster, not just weekly aggregate data."),
}


DEFINITION = {
    "definisi": "An alert appears when cases of a disease or syndrome exceed its specified threshold. The threshold differs by disease.",
    "bukan": "An alert does not necessarily mean an outbreak; it only means the threshold was crossed.",
    "wajib": "Surveillance staff must verify every alert and its underlying data.",
    "respons": "A response records alert verification, data validation, investigation and findings, and follow-up plans when cases are confirmed.",
    "indikator": "SKDR uses alert response as a performance measure: at least 80% of districts/cities should respond to early warnings, with a response expected within 24 hours (2020–2024 national development target).",
    "klb": "An outbreak (KLB) is an epidemiologically significant rise in illness or deaths in an area over a period that may develop into an epidemic (Regulation 1501/2010).",
    "sumber": "Ministry of Health SKDR guidance, alert indicator, verification, early warning and response chapters, and Annex 3. Outbreak definition: Regulation 1501/2010.",
    "catatan": "In SINYAL, 'alert' is reserved for a rule with an official threshold. SINYAL-designed rules are called 'statistical signals'. All require verification before being accepted as true.",
}


GAPS = [
    ("Human", "M3: twofold SARI rise, adapted from SKDR Annex 3; M4: three successive rises, Regulation 1501/2010.",
     "Threshold for sentinel ILI; one suspected bird flu case and clusters require individual records.",
     "Current sentinel ILI-SARI technical guidance and the ILI page of SKDR Annex 3."),
    ("Animal", "H2 and H3: laboratory-confirmed HPAI occurrence and detection, WOAH Terrestrial Code Articles 10.4.1 and 1.1.2.",
     "Sudden-death threshold (H1), a numeric definition of unexpected rise, and diseases other than HPAI.",
     "Ministry of Agriculture HPAI and zoonosis surveillance guidance; iSIKHNAS suspected and confirmed case definitions."),
    ("Environment", "No disease alert threshold for climate was identified in the reviewed sources.",
     "Rainfall and temperature anomalies (L1) are supporting context, not alerts.",
     "Official climate anomaly classification and disease-specific epidemiology before treating climate as an alert."),
]


GLOSSARY = [
    ("Indicator", "A measure monitored for a district/city each ISO week, such as sentinel ILI cases or rainfall."),
    ("Threshold", "The value above or below which an indicator is considered unusual. It must have a clear source."),
    ("Alert", "A signal based on an official case threshold (SKDR guidance). Data must be verified; it does not establish an outbreak."),
    ("Indication of outbreak criteria", "Aggregate data meet one cited outbreak criterion. Verification is required; this does not declare an outbreak."),
    ("SINYAL statistical signal", "An indicator crosses an experimental SINYAL-designed threshold that is not yet an official alert."),
    ("Supporting signal", "An unusual contributing factor, such as rain or temperature. It is context, not a disease case."),
    ("Signaling sector", "A human, animal or environment sector with at least one signal in that district and week. There can be 0 to 3."),
    ("Cross-sector finding", "A district and week with signals in at least two sectors; reviewed under Review findings."),
    ("Signal and finding", "A signal is one indicator crossing one rule. A finding combines at least two signaling sectors in one district and week."),
    ("Verification", "Surveillance staff check whether a signal and its data reflect a real event."),
    ("Response", "Verification and data validation, investigation and findings, and a follow-up plan where needed."),
    ("No data", "The sector did not report that week. It does not mean zero cases or that the area is safe."),
]


INDICATORS = [
    ("Sentinel ILI cases at community health centers", "cases per week across sentinel sites in the district/city", "Ministry of Health ILI-SARI surveillance site, weekly location data",
     "ILI cases exceed the seasonal baseline (M1), the recent four-week average when history is short (M2), or rise for three consecutive weeks (M4), with at least five cases.",
     "Not all ILI cases in the district/city; only sentinel sites. Not proof of an outbreak or local transmission.",
     ["Is mean plus 2 SD an appropriate ILI threshold and minimum count?", "How should changes in the number of reporting sentinel sites be handled?"]),
    ("Sentinel SARI cases at hospitals", "cases per week across sentinel hospitals in the district/city", "Ministry of Health ILI-SARI surveillance site, weekly location data",
     "As for ILI, plus a doubling from the preceding week (M3, adapted from the SKDR pneumonia rule).",
     "Not all SARI in the district/city. One hospital can dominate the count. Sentinel SARI differs from SKDR pneumonia.",
     ["Is a twofold SARI increase appropriate when counts are small?", "Should SARI and ILI be separate or one respiratory signal?"]),
    ("Influenza specimens and national positivity (FluNet)", "specimens per week; national percent positive", "Sentinel specimens; WHO FluNet nationally",
     "Does not trigger a local human-sector signal. National positivity is context only.",
     "Not a district/city indicator.", ["Should local positivity become an indicator if enough specimens are available?"]),
    ("Sudden animal deaths (weekly reports)", "animals per week by species", "Uploaded animal data (CSV)",
     "At least one sudden animal death in the district/city or a neighbor within ±2 weeks. The count threshold is a SINYAL-designed statistical signal.",
     "Not an official alert or confirmation of a particular disease. A single death may have an ordinary cause.",
     ["What death count or proportion is appropriate by species?", "Should neighboring districts count?"]),
    ("Positive animal laboratory tests (HPAI by default)", "positive samples per week", "Uploaded animal data (CSV) with disease identified",
     "A positive test for a relevant disease in the district/city or a neighbor within ±2 weeks, informed by WOAH HPAI occurrence and reporting rules.",
     "Not confirmation of a human outbreak. A positive test without a named disease is counted under H1 instead.",
     ["Which diseases besides HPAI should trigger a signal?", "Is the neighboring-area rule appropriate under WOAH's veterinary-zone approach?"]),
    ("Confirmed animal disease events (monthly situation report)", "events and cases per month by district/city", "Ministry of Agriculture situation report (iSIKHNAS)",
     "A confirmed relevant disease event (HPAI by default) signals all ISO weeks overlapping its report month.",
     "The exact event date is unknown. This does not declare an outbreak; other diseases are information only.",
     ["Which animal diseases are relevant to One Health?", "How should monthly animal events align with weekly human signals?"]),
    ("Weekly rainfall", "mm per week", "CHIRPS and NASA POWER; ERA5 stored but not scored",
     "Rainfall differs by more than 1.5 SD from the area's own history for that week, either wetter or drier.",
     "Not a disease cause and not disease-specific; both wet and dry anomalies can signal.",
     ["Should wet and dry anomalies be distinguished by disease?", "Should a lag between rain and cases be modeled?"]),
    ("Weekly average temperature", "°C", "NASA POWER",
     "Temperature differs by more than 1.5 SD from the area's own history for that week.",
     "Not an officially defined heatwave.", ["Is there a more suitable BMKG or health threshold?"]),
    ("Fire hotspots, PM2.5 and population", "hotspots per week; µg/m³; people", "NASA FIRMS, OpenAQ, CAMS, BPS and WorldPop",
     "Do not trigger a sector signal. These measures provide context for findings, such as smoke and population density.",
     "They do not count toward the number of signaling sectors.",
     ["Should wildfire smoke become an environment-sector signal?"]),
]


def localize(context, t):
    """Return an English-only view context without changing any rule calculation."""
    context = context.copy()
    rule_text = rule_copy(t)
    context["aturan"] = [
        {**rule, "sektor": SECTOR[rule["sektor"]], "nama": rule_text[rule["kode"]][0],
         "definisi": rule_text[rule["kode"]][1], "sumber": rule_text[rule["kode"]][2],
         "catatan": rule_text[rule["kode"]][3], "label_status": STATUS[rule["status"]],
         "label_jenis": TYPE[rule["jenis"]]} for rule in context["aturan"]
    ]
    context["rujukan_belum"] = [
        {**ref, "nama": REFERENCE[ref["kode"]][0], "definisi": REFERENCE[ref["kode"]][1],
         "sumber": REFERENCE[ref["kode"]][2], "alasan": REFERENCE[ref["kode"]][3]}
        for ref in context["rujukan_belum"]
    ]
    context["definisi_sinyal"] = DEFINITION
    context["jenis_sinyal"] = [
        ("kewaspadaan", "Alert", "Official threshold; verification required."),
        ("indikasi_klb", "Indication of reference criteria", "A cited criterion is met, but this is not an outbreak declaration."),
        ("statistik", "SINYAL statistical signal (experimental)", "A SINYAL-designed threshold; not an official alert."),
        ("penyerta", "Supporting context signal", "An unusual climate factor, not a disease case."),
    ]
    context["kesenjangan"] = [dict(zip(("sektor", "bersumber", "belum", "dokumen"), row)) for row in GAPS]
    context["glosarium"] = GLOSSARY
    context["kamus"] = [
        {**entry, "sektor": SECTOR[entry["sektor"]], "indikator": copy[0], "satuan": copy[1],
         "sumber": copy[2], "sinyal": copy[3], "bukan": copy[4], "terbuka": copy[5]}
        for entry, copy in zip(context["kamus"], INDICATORS, strict=True)
    ]
    context["sitasi"] = {
        "who_fluid": "WHO FluID (GISRS), xmart-api-public.who.int — attribution required; no WHO endorsement",
        "who_flunet": "WHO FluNet (GISRS), xmart-api-public.who.int — attribution required; no WHO endorsement",
        "skdr_pdf": "Ministry of Health SKDR weekly situation report (PDF) — experimental; seek written publication permission",
        "pkh_sitrep": "Ministry of Agriculture animal health situation report (iSIKHNAS) — seek written publication permission",
        "chirps_v3": "CHIRPS v3.0 daily 0.05° (UCSB Climate Hazards Center) — public domain; cite CHIRPS v3.0 and Funk et al. 2015",
        "chirps": "CHIRPS 2.0 daily 0.05° (UCSB Climate Hazards Center; Funk et al. 2015) — public domain",
        "nasa_power": "NASA LaRC POWER Project (MERRA-2) — public data; attribution requested",
    }
    context["lisensi"] = {
        "who_fluid": "WHO FluID/FluNet data obtained from xmart-api-public.who.int. Attribution required; no WHO endorsement.",
        "who_flunet": "WHO FluID/FluNet data obtained from xmart-api-public.who.int. Attribution required; no WHO endorsement.",
        "skdr_pdf": "License not stated. Seek written permission from the Ministry of Health before publication.",
        "pkh_sitrep": "License not stated. Seek written permission from the Ministry of Agriculture before publication.",
        "chirps_v3": "CHIRPS (UCSB Climate Hazards Center), public domain. Cite Funk et al. 2015 and CHIRPS v3.0.",
        "chirps": "CHIRPS (UCSB Climate Hazards Center), public domain. Cite Funk et al. 2015.",
        "nasa_power": "NASA LaRC POWER Project data are public; attribution requested.",
    }
    return context
