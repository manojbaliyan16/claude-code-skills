set('#item','bread'); click('#go');
test('sim-price','bread price',text('#out'),'bread: 45');
click('#reset');
test('sim-price','reset',text('#out'),'tea: 120');
