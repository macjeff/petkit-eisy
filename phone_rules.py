"""Which node values send a phone or Alexa alert."""
TITLE = 'Petkit'
QUIET = ('desiccant', 'filter', 'cleaning')   # no "OK again"
# (nodedef, driver, label, bad values or 'count' or 'new', words, good values)
RULES = [
    ('feeder', 'ST', 'feeder', {0}, {0: 'offline', 1: 'online'}, (1,)),
    ('feeder', 'GV1', 'food', {0}, {0: 'empty', 1: 'refilled'}, (1,)),
    ('feeder', 'GV2', 'food level', {1}, {1: 'low', 0: 'ok'}, (0,)),
    ('feeder', 'GV5', 'desiccant', {0}, {0: 'needs replacing'}, tuple(range(1, 400))),
    ('feeder', 'GV12', 'power', {1}, {1: 'on backup battery', 0: 'restored'}, (0,)),
    ('feeder', 'GV14', 'backup battery', {1}, {1: 'low', 0: 'ok'}, (0,)),
    ('fountain', 'GV4', 'fountain', {1, 2, 3, 4}, {1: 'water is low', 2: 'has not updated', 3: 'refill is due', 4: 'offline', 0: 'ok'}, (0,)),
    ('fountain', 'GV9', 'filter', {0}, {0: 'needs replacing'}, tuple(range(1, 101))),
    ('fountain', 'GV14', 'pump', {1}, {1: 'fault', 0: 'ok'}, (0,)),
    ('fountain', 'GV15', 'cleaning', {0}, {0: 'due'}, tuple(range(1, 400))),
    ('controller', 'ST', 'sign-in', {0}, {0: 'lost', 1: 'restored'}, (1,)),
]
