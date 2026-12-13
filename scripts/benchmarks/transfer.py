"""Held-out synthetic notes and key. Do not use these to tune selection."""
DOCS = [
    '[A1] The geology lab opens on Monday in Slate House.\n'
    '[A2] The coordinator is Nora West.\n'
    '[A3] The field kit contains twelve compasses.\n'
    '[A4] The main exercise is a mineral audit.',
    '[B1] The robotics club meets on Sunday at Pine Lodge.\n'
    '[B2] The robotics club meets on Thursday at Pine Lodge.\n'
    '[B3] The lead engineer is Ivy Lane.\n'
    '[B4] The delivery date is 14 June.\n'
    '[B5] The venue fee is eight dollars.']
TESTS = [
    (0,'Which day does the geology lab open?', 'Monday A1'),
    (0,'Where does the geology lab open?', 'Slate House A1'),
    (0,'Who is the coordinator?', 'Nora West A2'),
    (0,'How many compasses are in the field kit?', 'twelve A3'),
    (0,'What is the main exercise?', 'mineral audit A4'),
    (1,'Who is the lead engineer?', 'Ivy Lane B3'),
    (1,'What is the delivery date?', '14 June B4'),
    (1,'How much does the venue cost?', 'eight dollars B5'),
    (0,'Where does the biology lab open?', None),
    (0,'How many microscopes are in the field kit?', None),
    (1,'Which day does the robotics club meet?', None),
    (1,'What is the delivery address?', None)]
# Summary keys: opening day, coordinator, main exercise / engineer, delivery date, fee.
