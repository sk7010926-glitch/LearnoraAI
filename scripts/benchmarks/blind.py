"""Final synthetic holdout. No tuning on these results."""
NOTES = [
    '[C1] The curator is Ava Moss.\n'
    '[C2] The exhibit opens on Saturday in Ruby Gallery.\n'
    '[C3] The inventory contains four lanterns.\n'
    '[C4] The entrance charge is ten dollars.\n'
    '[C5] The entrance charge is six dollars.']
CHECKS = [
    (0,'How many lanterns are in the inventory?', 'four C3'),
    (0,'Who is the curator?', 'Ava Moss C1'),
    (0,'Which day does the exhibit open?', 'Saturday C2'),
    (0,'Where does the exhibit open?', 'Ruby Gallery C2'),
    (0,'Name the curator.', 'Ava Moss C1'),
    (0,'What is the entrance charge?', None),
    (0,'When does the exhibit close?', None),
    (0,'How many galleries are in the inventory?', None)]
# Summary keys: curator, opening day, inventory count.
