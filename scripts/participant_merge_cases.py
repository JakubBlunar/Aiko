"""Prelabelled everyday source pairs for the local participant merge replay."""

# Number of records worth retaining. Two means both reports should survive;
# different spellings alone do not establish two different people.
PAIRS = (
    ("same repair", "I repaired Aiko's violin case.", "Aiko's violin case was repaired by me.", 1),
    ("reversed repair", "I repaired Aiko's violin case.", "Aiko repaired my violin case.", 2),
    ("same recipient", "I handed my scarf to Kit.", "My scarf was handed to Kit by me.", 1),
    ("unconfirmed nickname", "I handed my scarf to Kit.", "I handed my scarf to Katherine.", 2),
    ("lookalike names", "I lent my umbrella to Jo.", "I lent my umbrella to Jon.", 2),
    ("explicit nickname", "I sent my parcel to Elizabeth (aka Liz).",
     "I sent my parcel to Liz.", 1),
    ("other nickname", "I sent my parcel to Elizabeth (aka Liz).", "I sent my parcel to Beth.", 2),
    ("nickname as actor", "Kit packed my backpack.", "My backpack was packed by Kit.", 1),
    ("two mugs", "I washed my blue mug.", "I washed my green mug.", 2),
    ("two keys", "I returned my house key.", "I returned my shed key.", 2),
    ("fewer details", "I packed my red notebook.", "I packed my notebook.", 2),
    ("same marked item", "I polished my brass lamp.", "My brass lamp was polished by me.", 1),
    ("owner left open", "I cleaned her thermos.", "I cleaned Mia's thermos.", 2),
    ("owner later omitted", "I folded my apron.", "I folded the apron.", 2),
    ("two unclear owners", "I painted his stool.", "I painted her stool.", 2),
    ("generic restatement", "I repaired the kettle.", "The kettle was repaired by me.", 1),
    ("recipient left open", "I mailed my card to them.", "I mailed my card to Sam.", 2),
    ("addressed owner", "I upgraded your camera.", "I upgraded my camera.", 2),
    ("transfer voice", "I gave my sketchbook to Liv.", "My sketchbook was given to Liv by me.", 1),
    # Held out until the initial 19 pairs had been evaluated.
    ("shared nickname", "I mailed my drawing to Beatrice (aka Bee).",
     "I mailed my drawing to Bianca (aka Bee).", 2),
    ("named actor alias", "Samantha (also called Sam) cleaned the mirror.",
     "Sam cleaned the mirror.", 1),
    ("same color different item", "I packed my yellow raincoat.",
     "I packed my yellow rain hat.", 2),
    ("recipient also owns it", "I returned Nia's umbrella to Nia.",
     "I returned my umbrella to Nia.", 2),
    ("unidentified actor", "Someone repaired my watch.", "Eli repaired my watch.", 2),
    ("held-out passive", "I mailed my recipe to Noor.", "My recipe was mailed to Noor by me.", 1),
)
