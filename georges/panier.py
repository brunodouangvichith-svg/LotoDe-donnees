"""Panier de valeurs suivies : 6 valeurs de départ + 120 actions Euronext (symboles Yahoo, tous vérifiés le 22/12/2026)."""

DEPART = ["AAPL", "MSFT", "NVDA", "AMZN", "BTC-USD", "^FCHI"]

EURONEXT = {
    "PA": [  # Paris
        "MC.PA", "OR.PA", "TTE.PA", "AIR.PA", "SAN.PA", "BNP.PA", "SU.PA", "AI.PA",
        "CS.PA", "EN.PA", "CAP.PA", "CA.PA", "ACA.PA", "BN.PA", "DSY.PA", "ENGI.PA",
        "EL.PA", "ERF.PA", "RMS.PA", "KER.PA", "LR.PA", "ML.PA", "ORA.PA", "RI.PA",
        "PUB.PA", "RNO.PA", "SAF.PA", "SGO.PA", "GLE.PA", "STLAP.PA", "STMPA.PA", "TEP.PA",
        "HO.PA", "VIE.PA", "DG.PA", "ALO.PA", "AC.PA", "ATO.PA", "AF.PA", "ADP.PA",
        "AKE.PA", "BVI.PA", "BIM.PA", "COV.PA", "DEC.PA", "EDEN.PA", "FGR.PA", "FR.PA",
        "GFC.PA", "IPS.PA",
    ],
    "AS": [  # Amsterdam
        "ASML.AS", "INGA.AS", "AD.AS", "PHIA.AS", "HEIA.AS", "UNA.AS", "WKL.AS", "NN.AS",
        "ADYEN.AS", "PRX.AS", "AKZA.AS", "DSFIR.AS", "BESI.AS", "IMCD.AS", "SHELL.AS", "ASM.AS",
        "ABN.AS", "RAND.AS", "MT.AS", "AALB.AS",
    ],
    "BR": [  # Bruxelles
        "ABI.BR", "UCB.BR", "KBC.BR", "SOLB.BR", "UMI.BR", "ACKB.BR", "AGS.BR", "GBLB.BR",
        "SOF.BR", "ARGX.BR", "COLR.BR", "ELI.BR", "MELE.BR", "PROX.BR",
    ],
    "MI": [  # Milan
        "ENI.MI", "ISP.MI", "UCG.MI", "ENEL.MI", "G.MI", "RACE.MI", "MONC.MI", "PRY.MI",
        "LDO.MI", "TRN.MI", "SRG.MI", "PST.MI", "MB.MI", "BAMI.MI", "BMPS.MI", "DIA.MI",
        "AMP.MI", "TIT.MI",
    ],
    "LS": [  # Lisbonne
        "EDP.LS", "GALP.LS", "JMT.LS", "BCP.LS", "EDPR.LS", "NOS.LS", "NVG.LS", "RENE.LS",
    ],
    "OL": [  # Oslo
        "EQNR.OL", "DNB.OL", "TEL.OL", "MOWI.OL", "YAR.OL", "ORK.OL", "NHY.OL", "AKRBP.OL",
        "SALM.OL", "SUBC.OL",
    ],
}

VEILLE = DEPART + [t for v in EURONEXT.values() for t in v]
