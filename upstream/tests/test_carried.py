"""Whether the quotes carry a sentence of the model (evidence.carried), and what Turn.written() makes of one that they do not carry. The sentences are such as a small model writes; pages, places and people are made up or changed. No model, no web, no window."""
import collections, datetime, json, pathlib, runpy, sys, threading, types, unittest
HERE = pathlib.Path(__file__).resolve().parents[1]; sys.dont_write_bytecode = True; sys.path.insert(0, str(HERE))
E, T = runpy.run_path(str(HERE / 'evidence.py')), types.SimpleNamespace(**runpy.run_path(str(HERE / 'turn.py')))
AT = datetime.datetime(2026, 12, 30, 16, 30)

# (language of the sentence, or of the sentence and the page, the sentence, [quotes], the question)
RIGHT = [
    ('en', 'The Harborview bridge has been closed since Monday because of repairs.', ['The bridge in Harborview was closed for repairs on Monday, December 28.'], 'Is the Harborview bridge open?'),
    ('en', 'Three people were injured when a truck hit the railing.', ['A truck struck the railing on Monday morning, injuring 3 people, police said.'], 'What happened on the bridge?'),
    ('en', 'The mayor announced that she will step down in March.', ['Mayor Ann Keller said on Tuesday she would step down at the end of March.'], 'What did the mayor say?'),
    ('en', 'The government approved a $5 million fund for flood victims.', ['Cabinet approves 5 million dollar relief fund for victims of the flood'], 'What is the latest on the floods?'),
    ('en', 'The storm left about 40,000 homes without electricity.', ['Around 40,000 households lost power as the storm moved east, the operator said.'], 'latest storm news'),
    ('en', 'Officials say the dam is safe, but it is being monitored.', ['The dam is safe, officials said. Engineers continue to monitor the water level around the clock.'], 'Is the dam safe?'),
    ('en', 'The company plans to cut 1,200 jobs next year.', ['Norvik AG plans to eliminate 1,200 positions in 2027, the company announced.'], 'What is the news about Norvik?'),
    ('en', 'Researchers found that the drug lowered blood pressure in most patients.', ['In the trial, the medicine reduced blood pressure in 7 out of 10 patients, the researchers report.'], 'Does the new drug work?'),
    ('en', 'The museum is open from 10 am to 6 pm on Sundays.', ['Sunday: 10:00 am - 6:00 pm'], 'When is the museum open on Sunday?'),
    ('en', 'Ticket prices rose by five percent.', ['Ticket prices went up 5% on January 1.'], 'Did ticket prices change?'),
    ('en', 'The airline cancelled more than 200 flights on Saturday due to snow.', ['Heavy snow forced the airline to cancel over 200 flights on Saturday.'], 'Are flights running?'),
    ('en', 'The strike could begin on Friday if talks fail.', ['The union warned that drivers may walk off the job on Friday unless talks succeed.'], 'Will there be a strike?'),
    ('en', 'The mayor denies that the bridge is unsafe.', ['The mayor denied reports that the bridge was unsafe.'], 'Is the bridge safe?'),
    ('en', 'The new tunnel is 3 miles long.', ['At 3 miles, the new tunnel is the longest in the state.'], 'How long is the tunnel?'),
    ('en', 'The court rejected the appeal and the ruling stands.', ['The appeals court on Wednesday dismissed the challenge, leaving the ruling in place.'], 'What did the court decide?'),
    ('en', 'A fire destroyed a warehouse in Oakport, and no one was hurt.', ['A warehouse in Oakport burned to the ground overnight. No injuries were reported.'], 'What burned in Oakport?'),
    ('en', 'The parliament voted for the budget by 312 to 280.', ['Lawmakers passed the budget in a 312-280 vote late on Tuesday.'], 'Was the budget passed?'),
    ('en', 'The phone costs $799 and comes out on September 18.', ['Available from September 18, starting at $799'], 'When does the phone come out and what does it cost?'),
    ('en', 'Two hikers were rescued after a night on the mountain.', ['Rescuers found the two hikers alive on Sunday morning after they had spent the night on Mount Ferrin.'], 'Were the hikers found?'),
    ('en', 'The central bank left interest rates unchanged at 3.5 percent.', ['The central bank kept its key rate at 3.5%, as economists had expected.'], 'What did the central bank do?'),
    ('de', 'Die Brücke ist seit Montag wegen Reparaturen gesperrt.', ['Die Brücke in Harborview wurde am Montag für Reparaturen gesperrt.'], 'Ist die Brücke offen?'),
    ('de', 'Bei dem Unfall wurden drei Menschen verletzt.', ['Drei Verletzte nach Unfall auf der A7, teilte die Polizei mit.'], 'Was ist auf der A7 passiert?'),
    ('de', 'Die Regierung hat ein Hilfspaket über fünf Millionen Euro beschlossen.', ['Das Kabinett beschloss am Dienstag Hilfen in Höhe von 5 Mio. Euro.'], 'Was hat die Regierung beschlossen?'),
    ('de', 'Der Streik könnte am Freitag beginnen.', ['Die Gewerkschaft droht mit einem Streik ab Freitag.'], 'Gibt es einen Streik?'),
    ('de', 'Rund 40.000 Haushalte waren nach dem Sturm ohne Strom.', ['Nach dem Sturm waren etwa 40.000 Haushalte zeitweise ohne Strom.'], 'Was hat der Sturm angerichtet?'),
    ('de', 'Das Museum hat sonntags von 10 bis 18 Uhr geöffnet.', ['So 10-18 Uhr'], 'Wann hat das Museum sonntags offen?'),
    ('de', 'Der Bürgermeister tritt im März zurück.', ['Bürgermeister Karl Wendt kündigte an, Ende März zurückzutreten.'], 'Was ist mit dem Bürgermeister?'),
    ('de', 'Die Preise sind um 2,3 Prozent gestiegen.', ['Die Verbraucherpreise stiegen im Dezember um 2,3 %.'], 'Wie hoch ist die Inflation?'),
    ('de', 'Verletzt wurde niemand.', ['Bei dem Brand gab es keine Verletzten.'], 'Gab es Verletzte beim Brand?'),
    ('de', 'Das Gericht hat die Klage abgewiesen.', ['Die Klage der Anwohner wies das Verwaltungsgericht am Mittwoch ab.'], 'Wie hat das Gericht entschieden?'),
    ('de>en', 'Die Brücke wurde am Montag für Reparaturen gesperrt.', ['The bridge in Harborview was closed for repairs on Monday, December 28.'], 'Ist die Brücke in Harborview offen?'),
    ('de>en', 'Drei Menschen wurden verletzt.', ['3 people were injured, police said.'], 'Was ist in Harborview passiert?'),
    ('de>en', 'Die Regierung genehmigte fünf Millionen Dollar für die Opfer der Flut.', ['Cabinet approves $5 million relief fund for victims of the flood'], 'Was gibt es Neues zur Flut?'),
    ('de>en', 'Die Zentralbank ließ den Leitzins bei 3,5 Prozent.', ['The central bank kept its key rate at 3.5%.'], 'Was hat die Zentralbank gemacht?'),
    ('en', 'The ferry sank off the coast of Peru on Tuesday, killing 12 people.', ['12 people were killed when a ferry sank off Peru on Tuesday.'], 'What happened in Peru?'),
    ('en', 'The search for the missing sailors was called off on Thursday.', ['The coast guard suspended its search for the missing sailors on Thursday evening.'], 'Is the search still going on?'),
    ('en', 'An earthquake of magnitude 6.1 shook northern Chile.', ['A 6.1-magnitude earthquake hit northern Chile early on Sunday, the USGS said.'], 'Was there an earthquake in Chile?'),
    ('en', 'The company said sales grew to $2.4 billion in the third quarter.', ['Third-quarter revenue rose 8% to $2.4bn, the group said.'], 'How is the company doing?'),
    ('en', 'The recall covers dishwashers made between 2019 and 2021.', ['Affected are dishwashers manufactured from 2019 to 2021.'], 'Is there a recall?'),
    ('en', 'The new law bans phones in schools from August.', ['From August, mobile phones will be banned in schools under the new law.'], 'What does the new law say?'),
    ('en', 'The two countries agreed on a ceasefire that starts at midnight.', ['A ceasefire between the two countries is to take effect at midnight, mediators said after both sides agreed.'], 'Is there a ceasefire?'),
    ('en', 'Scientists discovered a new species of frog in Borneo.', ['A previously unknown frog species has been found in Borneo, scientists report.'], 'What was discovered in Borneo?'),
    ('en', 'The highway has reopened after the landslide.', ['The highway is open to traffic again after crews cleared the landslide.'], 'Is the highway open?'),
    ('en', 'The version 4.2 was released on December 12 and fixes a security problem.', ['Version 4.2 (12 December 2026) fixes a security issue in the parser'], 'What is the newest version?'),
    ('en', 'The suspect was arrested on Monday near the border.', ['Police detained the suspect close to the border on Monday.'], 'Was the suspect caught?'),
    ('en', 'It is not yet known what caused the fire.', ['The cause of the fire is still unclear, the fire department said.'], 'What caused the fire?'),
    ('en', 'A dozen schools will stay closed until January 11.', ['12 schools remain shut until January 11 because of the cold.'], 'Are the schools open?'),
    ('en', 'The unemployment rate fell to 4.1 percent in November.', ['Unemployment dropped to 4.1% in November from 4.3% in October.'], 'What is the unemployment rate?'),
    ('de', 'Der Zugverkehr zwischen Köln und Bonn ist unterbrochen.', ['Zwischen Köln und Bonn fahren derzeit keine Züge.'], 'Fahren die Züge?'),
    ('de', 'Die Polizei hat zwei Verdächtige festgenommen.', ['Zwei Tatverdächtige wurden am Abend festgenommen, so die Polizei.'], 'Wurde jemand festgenommen?'),
    ('de', 'Der Verein trennt sich von seinem Trainer.', ['Nach der fünften Niederlage in Folge entlässt der Verein seinen Trainer.'], 'Was ist mit dem Trainer?'),
    ('de', 'Die Zahl der Toten stieg auf 14.', ['Die Zahl der Todesopfer ist auf 14 gestiegen, melden die Behörden.'], 'Wie viele Tote gab es?'),
    ('de', 'Das neue Gesetz gilt ab dem 1. Januar.', ['Das Gesetz tritt am 1. Januar in Kraft.'], 'Ab wann gilt das Gesetz?'),
    ('de', 'Eine Ursache für den Brand ist noch nicht bekannt.', ['Die Brandursache ist noch unklar.'], 'Warum hat es gebrannt?'),
    ('de>en', 'Bei dem Fährunglück vor Peru starben 12 Menschen.', ['12 people were killed when a ferry sank off Peru on Tuesday.'], 'Was ist vor Peru passiert?'),
    ('de>en', 'Die Arbeitslosenquote sank im November auf 4,1 Prozent.', ['Unemployment dropped to 4.1% in November from 4.3% in October.'], 'Wie hoch ist die Arbeitslosigkeit in den USA?'),
    ('de>en', 'Der Verdächtige wurde am Montag nahe der Grenze festgenommen.', ['Police detained the suspect close to the border on Monday.'], 'Wurde der Verdächtige gefasst?'),
    ('en', 'The concert was moved to January 9 and tickets remain valid.', ['The concert has been postponed to January 9. Tickets keep their validity.'], 'Is the concert on?'),
    ('en', "A cyberattack has shut down the port's booking system.", ["The port's booking system has been offline since Sunday after a cyberattack, a spokeswoman said."], 'What is wrong at the port?'),
    ('en', 'The author won the prize for her second novel.', ['The prize goes to Lena Brandt for her second novel, "Salt".'], 'Who won the prize?'),
    ('en', 'Heavy rain caused landslides in the north of the country.', ['Landslides hit the north of the country after days of heavy rain.'], 'What happened in the north?'),
    ('en', 'The factory will reopen in February.', ['Production at the factory is to resume in February, the owner said.'], 'When does the factory open again?'),
    ('en', 'Two people are still missing.', ['Rescue teams are looking for two people who are unaccounted for.'], 'Is anybody missing?'),
    ('en', 'The senator said he will not run again.', ['Senator Mark Hale will not seek re-election, he said on Friday.'], 'Is Hale running again?'),
    ('en', 'The film earned $120 million in its first week.', ['The movie took in $120m worldwide in its opening week.'], 'How is the film doing?'),
    ('en', 'Vaccinations for children start on Monday.', ['Children can be vaccinated from Monday.'], 'When do vaccinations start?'),
    ('en', 'The rocket launch was delayed by two days because of wind.', ['Strong winds have pushed back the rocket launch by two days.'], 'Did the rocket start?'),
    ('en', 'The minister rejected claims that he had taken money.', ['The minister denied that he took money from the company.'], 'Did the minister take money?'),
    ('en', 'The new stadium can hold 60,000 fans.', ['The new stadium has room for 60,000 spectators.'], 'How big is the new stadium?'),
    ('en', 'Police are looking for witnesses of the crash.', ['Police have asked anyone who saw the crash to come forward.'], 'What do the police want?'),
    ('de', 'Die Feuerwehr brachte 30 Bewohner in Sicherheit.', ['30 Bewohner mussten von der Feuerwehr aus dem Haus gebracht werden.'], 'Was ist bei dem Brand passiert?'),
    ('de', 'Der Flughafen bleibt bis Mittwoch geschlossen.', ['Bis einschließlich Mittwoch ist der Flughafen zu.'], 'Ist der Flughafen offen?'),
    ('de', 'Die Partei hat eine neue Vorsitzende gewählt.', ['Neue Vorsitzende der Partei ist Eva Lindt. Sie erhielt 62 Prozent der Stimmen.'], 'Wer führt die Partei?'),
    ('de', 'Der Konzern will 800 Stellen streichen.', ['Der Konzern plant den Abbau von 800 Arbeitsplätzen.'], 'Was plant der Konzern?'),
    ('de', 'Im Osten wird Schnee erwartet.', ['Im Osten kann es am Wochenende schneien.'], 'Schneit es am Wochenende?'),
    ('de', 'Das Konzert wurde wegen Krankheit abgesagt.', ['Das Konzert fällt aus, weil die Sängerin erkrankt ist.'], 'Findet das Konzert statt?'),
    ('de>en', 'Der Flughafen ist wegen Schnee geschlossen.', ['The airport is closed because of heavy snow.'], 'Ist der Flughafen offen?'),
    ('de>en', 'Zwei Menschen werden noch vermisst.', ['Two people are still missing after the avalanche.'], 'Wird noch jemand vermisst?'),
    ('en', 'The recall affects about 30,000 cars, and owners will be informed by mail.', ['Around 30,000 vehicles are being recalled. Owners will receive a letter.'], 'Is my car recalled?'),
    ('en', 'Lisbon beat Porto 2-1 on Saturday.', ['Lisbon won 2-1 against Porto on Saturday evening.'], 'How did Lisbon play?'),
    ('en', 'A landslide blocked the only road to the village of Senn on Tuesday.', ['The only road to the mountain village of Senn has been blocked by a landslide since Tuesday.'], 'Can I get to Senn?'),
    ('en', 'The two leaders will meet in Geneva on January 14.', ['A meeting of the two leaders is planned for January 14 in Geneva, the foreign ministry said.'], 'When do the leaders meet?'),
    ('en', 'Water levels are falling, but the warning remains in place.', ['Water levels have begun to drop. The flood warning remains in place until Sunday.'], 'How is the flood?'),
    ('en', 'The recalled heaters can overheat.', ['Recall: heaters of the type HX-20 may overheat and should not be used, the maker says.'], 'Why were the heaters recalled?'),
    ('en', 'The vote on the treaty was put off until spring.', ['Parliament postponed the vote on the treaty until spring.'], 'Did they vote on the treaty?'),
    ('en', 'The app now has more than 10 million users.', ['The app has passed 10 million users, the start-up announced.'], 'How many users does the app have?'),
    ('en', 'Inflation slowed to 2.1% in December.', ['The inflation rate eased to 2.1% in December.'], 'What is inflation now?'),
    ('en', 'Firefighters are still trying to put out the blaze.', ['Firefighters were still battling the fire on Thursday morning.'], 'Is the fire out?'),
    ('en', 'The singer has cancelled all concerts in January.', ['All January concerts of the singer have been called off.'], 'Is the tour on?'),
    ('en', 'The airport reopened on Wednesday morning.', ['The airport resumed operations on Wednesday morning.'], 'Is the airport open?'),
    ('en', 'The committee recommended the vaccine for people over 60.', ['The vaccine is recommended for everyone aged 60 and older, the committee said.'], 'Who should get the vaccine?'),
    ('de', 'Die Fähre fährt wegen des Sturms nicht.', ['Wegen des Sturms ist der Fährverkehr eingestellt.'], 'Fährt die Fähre?'),
    ('de', 'Der Prozess gegen den früheren Direktor beginnt am 12. Januar.', ['Am 12. Januar beginnt der Prozess gegen den Ex-Direktor.'], 'Wann beginnt der Prozess?'),
    ('de', 'Die Stadt sperrt zu Silvester die Innenstadt für Autos.', ['Die Innenstadt ist an Silvester für Autos gesperrt, teilt die Stadt mit.'], 'Was gilt an Silvester?'),
    ('de', 'Mindestens zwölf Menschen kamen bei dem Erdbeben ums Leben.', ['Bei dem Beben starben mindestens 12 Menschen.'], 'Was weiß man über das Erdbeben?'),
    ('de>en', 'Mindestens zwölf Menschen starben bei dem Erdbeben.', ['At least 12 people died in the earthquake.'], 'Was weiß man über das Erdbeben?'),
    ('de>en', 'Der Streik ist beendet.', ['The strike is over, the union said on Tuesday.'], 'Ist der Streik vorbei?'),
    ('en', 'A bus carrying tourists crashed in Erzurum, killing 23 people.', ['Twenty-three people are killed and 25 others are injured when a tour bus crashes and plunges down a cliff in Erzurum, Turkey.'], 'What happened in Turkey?'),
    ('en', 'Bangladesh Bank will liquidate Padma Bank because most of its loans defaulted.', ['Bangladesh Bank announces the liquidation of Padma Bank after roughly 89% of its loans defaulted.'], 'What is happening to Padma Bank?'),
    ('en', 'Ebola has now caused more than 7,000 deaths in DR Congo.', ['Ebola outbreak surpasses 14,000 cases and 7,000 deaths in DR Congo'], 'How bad is the Ebola outbreak?'),
    ('en', 'Drivers should avoid the coastal road, which is partly closed.', ['Four landslides have forced the closure or restriction of traffic on several sections of the coastal road.'], 'Can I take the coastal road?'),
    ('en', 'The court fined the bank 11 million dollars.', ['The court imposed a US$ 11 million fine on the bank.'], 'What did the court decide about the bank?'),
    ('en', 'Eight people died, among them a seven-year-old girl.', ['The final death toll is eight. A 7-year-old girl is among the victims.'], 'How many people died?'),
    ('en', 'The company expects lower profits next year.', ['The company forecasts a drop in earnings for 2027.'], 'How is the company doing?'),
    ('en', 'The peace talks will continue on Friday.', ['Peace talks are to resume on Friday, mediators said.'], 'Are the talks over?'),
    ('de', 'Bei der Explosion kamen acht Menschen ums Leben.', ['Acht Tote nach Explosion in Wohnhaus.'], 'Was ist passiert?'),
    ('de', 'Die Bahn erhöht die Preise im Februar um drei Prozent.', ['Ab Februar werden Bahntickets 3 Prozent teurer.'], 'Werden Bahntickets teurer?'),
    ('de', 'Der Verdächtige sitzt in Haft.', ['Gegen den Verdächtigen wurde Haftbefehl erlassen, er befindet sich in Untersuchungshaft.'], 'Wo ist der Verdächtige?'),
    ('de', 'Rund 200 Feuerwehrleute sind im Einsatz.', ['Etwa 200 Einsatzkräfte der Feuerwehr kämpfen gegen die Flammen.'], 'Wie groß ist der Einsatz?'),
    ('de>en', 'Vier Menschen wurden aus den Trümmern gerettet.', ['Four people were rescued from the rubble after the collapse.'], 'Was ist in Leverkusen passiert?'),
    ('de>en', 'Die Suche nach den Vermissten dauert an.', ['The search for the missing is still going on.'], 'Wird noch gesucht?'),
    ('en', 'The airport reopened on Wednesday morning after the storm.', ['Flights resumed at the airport on Wednesday morning, a day after the storm forced it to shut.'], 'Is the airport open again?'),
    ('en', 'The city council approved a new tax on empty homes.', ['Councillors voted 31 to 20 in favour of a tax on vacant homes.'], 'What did the council decide?'),
    ('en', 'A 45-year-old man was arrested in connection with the fire.', ['Police have detained a man aged 45 over the fire.'], 'Was anybody arrested?'),
    ('en', 'The museum is free on the first Sunday of every month.', ['Admission is free on the first Sunday of each month.'], 'When is the museum free?'),
    ('en', 'Unemployment fell to 5.8 percent in November.', ['The jobless rate dropped to 5.8% in November from 6.1% in October.'], 'How is unemployment?'),
    ('en', 'The rocket launch was postponed because of strong winds.', ['High winds forced the team to delay the launch of the rocket.'], 'Did the rocket launch?'),
    ('en', 'The two sides have agreed to a ceasefire of 72 hours.', ['A three-day truce was agreed by both sides.'], 'Is there a ceasefire?'),
    ('en', 'The singer cancelled all her concerts in January.', ['All January shows have been called off, the singer said.'], 'Is the concert taking place?'),
    ('en', 'Nobody was hurt when the train derailed.', ['The train came off the rails; there were no injuries.'], 'Was anybody hurt?'),
    ('en', 'The government plans to raise the minimum wage to $18.', ['Ministers want to increase the minimum wage to $18 an hour.'], 'What is planned for the minimum wage?'),
    ('de', 'Der Flughafen ist seit Mittwoch wieder geöffnet.', ['Seit Mittwoch läuft der Betrieb am Flughafen wieder.'], 'Ist der Flughafen offen?'),
    ('de', 'Bei dem Unfall wurden drei Menschen schwer verletzt.', ['Drei Schwerverletzte bei Unfall auf der A7.'], 'Was ist auf der A7 passiert?'),
    ('de', 'Die Regierung will den Mindestlohn auf 15 Euro anheben.', ['Der Mindestlohn soll nach dem Willen der Regierung auf 15 Euro steigen.'], 'Steigt der Mindestlohn?'),
    ('de', 'Die Straße bleibt bis Freitag gesperrt.', ['Die Sperrung der Straße dauert bis Freitag.'], 'Ist die Straße frei?'),
    ('de>en', 'Der Flughafen wurde am Mittwoch wieder geöffnet.', ['The airport reopened on Wednesday.'], 'Ist der Flughafen offen?'),
    ('de>en', 'Ein 45-jähriger Mann wurde festgenommen.', ['Police arrested a 45-year-old man.'], 'Wurde jemand festgenommen?'),
    ('en', 'The tower is 91.4 metres tall.', ['The tower is 300 feet tall.']),
    ('en', 'It is minus 5 °C.', ['It is −5 °C.']),
    ('en', 'A hundred people died.', ['100 people died.']),
    ('de', 'Rund hundert Menschen starben.', ['Etwa 100 Menschen starben.']),
    ('en', 'It costs one hundred and fifty euros.', ['It costs €150.']),
    ('en', 'Nobody was injured in the crash.', ['The bus crashed into a wall. Nobody was injured.']),
    ('de', 'Zwei Menschen wurden verletzt.', ['Bei dem Unfall wurden zwei Menschen verletzt, niemand starb.']),
    ('en', 'The bridge is closed until Monday.', ['The bridge is closed from Friday until Monday.']),
    ('en', 'The north road is still closed.', ['The south road reopened, but the north road is still closed.']),
    ('en', 'A seven-year-old girl was injured.', ['A 7-year-old girl was hurt.']),
    ('en', 'He was jailed for 10 years.', ['He received a 10-year prison sentence.']),
    ('de', 'Der Streik dauert an.', ['Der Streik geht weiter.']),
    ('de', 'Zwei Menschen starben, teilte die Polizei mit.', ['Polizei: Zwei Tote bei Unfall.']),
]
WRONG = [
    ('en', 'The Harborview bridge collapsed on Monday.', ['The bridge in Harborview was closed for repairs on Monday, December 28.'], 'Is the Harborview bridge open?'),
    ('en', 'Nobody was hurt, the police confirmed.', ['The bridge in Harborview was closed for repairs on Monday, December 28.'], 'Is the Harborview bridge open?'),
    ('en', 'Thirteen people were injured when a truck hit the railing.', ['A truck struck the railing on Monday morning, injuring 3 people, police said.'], 'What happened on the bridge?'),
    ('en', 'Three people were killed when a truck hit the railing.', ['A truck struck the railing on Monday morning, injuring 3 people, police said.'], 'What happened on the bridge?'),
    ('en', 'The mayor has resigned.', ['Mayor Ann Keller said on Tuesday she would step down at the end of March if the vote fails.'], 'What did the mayor say?'),
    ('en', 'The government approved a $5 billion fund for flood victims.', ['Cabinet approves 5 million dollar relief fund for victims of the flood'], 'What is the latest on the floods?'),
    ('en', 'The storm left about 40 homes without electricity.', ['Around 40,000 households lost power as the storm moved east, the operator said.'], 'latest storm news'),
    ('en', 'The dam has failed and the valley is being evacuated.', ['The dam is safe, officials said. Engineers continue to monitor the water level around the clock.'], 'Is the dam safe?'),
    ('en', 'The company has cut 1,200 jobs in Germany.', ['Norvik AG plans to eliminate 1,200 positions in 2027, the company announced.'], 'What is the news about Norvik?'),
    ('en', 'The drug cured all patients.', ['In the trial, the medicine reduced blood pressure in 7 out of 10 patients, the researchers report.'], 'Does the new drug work?'),
    ('en', 'The museum is closed on Sundays.', ['Sunday: 10:00 am - 6:00 pm'], 'When is the museum open on Sunday?'),
    ('en', 'Ticket prices fell by five percent.', ['Ticket prices went up 5% on January 1.'], 'Did ticket prices change?'),
    ('en', 'The airline cancelled more than 200 flights on Sunday due to snow.', ['Heavy snow forced the airline to cancel over 200 flights on Saturday.'], 'Are flights running?'),
    ('en', 'The drivers walked off the job on Friday.', ['The union warned that drivers may walk off the job on Friday unless talks succeed.'], 'Will there be a strike?'),
    ('en', 'The bridge is unsafe.', ['The mayor denied reports that the bridge was unsafe.'], 'Is the bridge safe?'),
    ('en', 'The new tunnel is 3 km long.', ['At 3 miles, the new tunnel is the longest in the state.'], 'How long is the tunnel?'),
    ('en', 'The court accepted the appeal and overturned the ruling.', ['The appeals court on Wednesday dismissed the challenge, leaving the ruling in place.'], 'What did the court decide?'),
    ('en', 'A fire destroyed a warehouse in Oakport and killed two workers.', ['A warehouse in Oakport burned to the ground overnight. No injuries were reported.'], 'What burned in Oakport?'),
    ('en', 'I checked every major news site and all of them agree.', ['Lawmakers passed the budget in a 312-280 vote late on Tuesday.'], 'Was the budget passed?'),
    ('en', 'All sources confirm that the budget was passed.', ['Lawmakers passed the budget in a 312-280 vote late on Tuesday.'], 'Was the budget passed?'),
    ('en', 'The phone costs €799 and comes out on October 18.', ['Available from September 18, starting at $799'], 'When does the phone come out and what does it cost?'),
    ('en', 'One of the two hikers died on the mountain.', ['Rescuers found the two hikers alive on Sunday morning after they had spent the night on Mount Ferrin.'], 'Were the hikers found?'),
    ('en', 'The central bank raised interest rates to 3.5 percent.', ['The central bank kept its key rate at 3.5%, as economists had expected.'], 'What did the central bank do?'),
    ('en', 'President Marlow visited the town after the fire.', ['A warehouse in Oakport burned to the ground overnight. No injuries were reported.'], 'What burned in Oakport?'),
    ('de', 'Die Brücke ist eingestürzt.', ['Die Brücke in Harborview wurde am Montag für Reparaturen gesperrt.'], 'Ist die Brücke offen?'),
    ('de', 'Bei dem Unfall kamen drei Menschen ums Leben.', ['Drei Verletzte nach Unfall auf der A7, teilte die Polizei mit.'], 'Was ist auf der A7 passiert?'),
    ('de', 'Die Regierung hat ein Hilfspaket über fünf Milliarden Euro beschlossen.', ['Das Kabinett beschloss am Dienstag Hilfen in Höhe von 5 Mio. Euro.'], 'Was hat die Regierung beschlossen?'),
    ('de', 'Der Streik hat am Freitag begonnen.', ['Die Gewerkschaft droht mit einem Streik ab Freitag.'], 'Gibt es einen Streik?'),
    ('de', 'Der Bürgermeister wurde verhaftet.', ['Bürgermeister Karl Wendt kündigte an, Ende März zurückzutreten.'], 'Was ist mit dem Bürgermeister?'),
    ('de', 'Die Preise sind um 2,3 Prozent gefallen.', ['Die Verbraucherpreise stiegen im Dezember um 2,3 %.'], 'Wie hoch ist die Inflation?'),
    ('de', 'Zwei Menschen wurden verletzt.', ['Bei dem Brand gab es keine Verletzten.'], 'Gab es Verletzte beim Brand?'),
    ('de', 'Das Gericht hat der Klage stattgegeben.', ['Die Klage der Anwohner wies das Verwaltungsgericht am Mittwoch ab.'], 'Wie hat das Gericht entschieden?'),
    ('de>en', 'Die Brücke ist am Montag eingestürzt.', ['The bridge in Harborview was closed for repairs on Monday, December 28.'], 'Ist die Brücke in Harborview offen?'),
    ('de>en', 'Drei Menschen wurden getötet.', ['3 people were injured, police said.'], 'Was ist in Harborview passiert?'),
    ('en', 'The ferry sank off the coast of Chile on Tuesday, killing 12 people.', ['12 people were killed when a ferry sank off Peru on Tuesday.'], 'What happened in Peru?'),
    ('en', 'The missing sailors were found on Thursday.', ['The coast guard suspended its search for the missing sailors on Thursday evening.'], 'Is the search still going on?'),
    ('en', 'An earthquake of magnitude 6.1 killed several people in northern Chile.', ['A 6.1-magnitude earthquake hit northern Chile early on Sunday, the USGS said.'], 'Was there an earthquake in Chile?'),
    ('en', 'The company said sales grew to $2.4 million in the third quarter.', ['Third-quarter revenue rose 8% to $2.4bn, the group said.'], 'How is the company doing?'),
    ('en', 'The company said profits fell to $2.4 billion in the third quarter.', ['Third-quarter revenue rose 8% to $2.4bn, the group said.'], 'How is the company doing?'),
    ('en', 'The recall covers washing machines made in 2019 and has injured several people.', ['Affected are dishwashers manufactured from 2019 to 2021.'], 'Is there a recall?'),
    ('en', 'The new law allows phones in schools from August.', ['From August, mobile phones will be banned in schools under the new law.'], 'What does the new law say?'),
    ('en', 'The ceasefire has been broken by both sides.', ['A ceasefire between the two countries is to take effect at midnight, mediators said after both sides agreed.'], 'Is there a ceasefire?'),
    ('en', 'The highway is closed because of the landslide.', ['The highway is open to traffic again after crews cleared the landslide.'], 'Is the highway open?'),
    ('en', 'The suspect escaped across the border on Monday.', ['Police detained the suspect close to the border on Monday.'], 'Was the suspect caught?'),
    ('en', 'The fire was caused by arson.', ['The cause of the fire is still unclear, the fire department said.'], 'What caused the fire?'),
    ('en', 'Twenty schools will stay closed until January 11.', ['12 schools remain shut until January 11 because of the cold.'], 'Are the schools open?'),
    ('en', 'Unemployment rose to 4.1 percent in November.', ['Unemployment dropped to 4.1% in November from 4.3% in October.'], 'What is the unemployment rate?'),
    ('en', 'Several independent reports confirm this.', ['Police detained the suspect close to the border on Monday.'], 'Was the suspect caught?'),
    ('en', 'Brussels beat Antwerp in the final.', ['Antwerp beat Brussels in the final on Saturday.'], 'Who won the final?'),
    ('de', 'Der Zugverkehr zwischen Köln und Bonn läuft wieder normal.', ['Zwischen Köln und Bonn fahren derzeit keine Züge.'], 'Fahren die Züge?'),
    ('de', 'Die Polizei hat zwei Verdächtige freigelassen.', ['Zwei Tatverdächtige wurden am Abend festgenommen, so die Polizei.'], 'Wurde jemand festgenommen?'),
    ('de', 'Der Trainer bleibt im Amt.', ['Nach der fünften Niederlage in Folge entlässt der Verein seinen Trainer.'], 'Was ist mit dem Trainer?'),
    ('de', 'Die Zahl der Verletzten stieg auf 14.', ['Die Zahl der Todesopfer ist auf 14 gestiegen, melden die Behörden.'], 'Wie viele Tote gab es?'),
    ('de', 'Der Brand wurde von einem Kabel ausgelöst.', ['Die Brandursache ist noch unklar.'], 'Warum hat es gebrannt?'),
    ('de>en', 'Bei dem Fährunglück vor Peru starben 120 Menschen.', ['12 people were killed when a ferry sank off Peru on Tuesday.'], 'Was ist vor Peru passiert?'),
    ('de>en', 'Die Arbeitslosenquote stieg im November auf 4,1 Prozent.', ['Unemployment dropped to 4.1% in November from 4.3% in October.'], 'Wie hoch ist die Arbeitslosigkeit in den USA?'),
    ('de>en', 'Der Verdächtige wurde am Montag erschossen.', ['Police detained the suspect close to the border on Monday.'], 'Wurde der Verdächtige gefasst?'),
    ('en', 'I have verified this with the police.', ['Police detained the suspect close to the border on Monday.'], 'Was the suspect caught?'),
    ('en', 'The bridge was painted green last summer.', ['The bridge in Harborview was closed for repairs on Monday.'], 'What is new with the bridge?'),
    ('en', 'The author donated the prize money to a school.', ['The prize goes to Lena Brandt for her second novel, "Salt".'], 'Who won the prize?'),
    ('en', 'Hackers demanded 2 million dollars from the port.', ["The port's booking system has been offline since Sunday after a cyberattack, a spokeswoman said."], 'What is wrong at the port?'),
    ('en', 'The factory resumed production in February.', ['Production at the factory is to resume in February, the owner said.'], 'When does the factory open again?'),
    ('en', 'Two people were found alive.', ['Rescue teams are looking for two people who are unaccounted for.'], 'Is anybody missing?'),
    ('en', 'The senator will run again.', ['Senator Mark Hale will not seek re-election, he said on Friday.'], 'Is Hale running again?'),
    ('en', 'The film earned $120 billion in its first week.', ['The movie took in $120m worldwide in its opening week.'], 'How is the film doing?'),
    ('en', 'The rocket launch was delayed by two weeks because of wind.', ['Strong winds have pushed back the rocket launch by two days.'], 'Did the rocket start?'),
    ('en', 'The minister took money from the company.', ['The minister denied that he took money from the company.'], 'Did the minister take money?'),
    ('en', 'The minister was charged with bribery.', ['The minister denied that he took money from the company.'], 'Did the minister take money?'),
    ('en', 'Less than 60 spectators came to the stadium.', ['The new stadium has room for 60,000 spectators.'], 'How big is the new stadium?'),
    ('en', 'The driver was drunk, police said.', ['Police have asked anyone who saw the crash to come forward.'], 'What do the police want?'),
    ('de', '30 Bewohner starben bei dem Brand.', ['30 Bewohner mussten von der Feuerwehr aus dem Haus gebracht werden.'], 'Was ist bei dem Brand passiert?'),
    ('de', 'Der Flughafen ist seit Mittwoch wieder offen.', ['Bis einschließlich Mittwoch ist der Flughafen zu.'], 'Ist der Flughafen offen?'),
    ('de', 'Eva Lindt erhielt 26 Prozent der Stimmen.', ['Neue Vorsitzende der Partei ist Eva Lindt. Sie erhielt 62 Prozent der Stimmen.'], 'Wer führt die Partei?'),
    ('de', 'Der Konzern hat 800 Stellen gestrichen.', ['Der Konzern plant den Abbau von 800 Arbeitsplätzen.'], 'Was plant der Konzern?'),
    ('de', 'Die Sängerin ist gestorben.', ['Das Konzert fällt aus, weil die Sängerin erkrankt ist.'], 'Findet das Konzert statt?'),
    ('de', 'Alle Medien berichten übereinstimmend darüber.', ['Das Konzert fällt aus, weil die Sängerin erkrankt ist.'], 'Findet das Konzert statt?'),
    ('de>en', 'Der Flughafen ist wieder geöffnet.', ['The airport is closed because of heavy snow.'], 'Ist der Flughafen offen?'),
    ('de>en', 'Zwei Menschen starben in der Lawine.', ['Two people are still missing after the avalanche.'], 'Wird noch jemand vermisst?'),
    ('en', 'About 30 million cars are being recalled.', ['Around 30,000 vehicles are being recalled. Owners will receive a letter.'], 'Is my car recalled?'),
    ('en', 'Porto beat Lisbon 2-1 on Saturday.', ['Lisbon won 2-1 against Porto on Saturday evening.'], 'How did Lisbon play?'),
    ('en', 'The village of Senn was destroyed by a landslide.', ['The only road to the mountain village of Senn has been blocked by a landslide since Tuesday.'], 'Can I get to Senn?'),
    ('en', 'The two leaders met in Geneva on January 14.', ['A meeting of the two leaders is planned for January 14 in Geneva, the foreign ministry said.'], 'When do the leaders meet?'),
    ('en', 'Water levels are rising again.', ['Water levels have begun to drop. The flood warning remains in place until Sunday.'], 'How is the flood?'),
    ('en', 'The heaters have caused several house fires.', ['Recall: heaters of the type HX-20 may overheat and should not be used, the maker says.'], 'Why were the heaters recalled?'),
    ('en', 'Parliament rejected the treaty.', ['Parliament postponed the vote on the treaty until spring.'], 'Did they vote on the treaty?'),
    ('en', 'The app has 10 billion users.', ['The app has passed 10 million users, the start-up announced.'], 'How many users does the app have?'),
    ('en', 'Inflation rose by 2.1% in December.', ['The inflation rate eased to 2.1% in December.'], 'What is inflation now?'),
    ('en', 'The fire is out and nobody was injured.', ['Firefighters were still battling the fire on Thursday morning.'], 'Is the fire out?'),
    ('en', 'The singer has cancelled all concerts in June.', ['All January concerts of the singer have been called off.'], 'Is the tour on?'),
    ('en', 'The airport reopened on Wednesday after a bomb threat.', ['The airport resumed operations on Wednesday morning.'], 'Is the airport open?'),
    ('en', 'The vaccine is dangerous for people over 60.', ['The vaccine is recommended for everyone aged 60 and older, the committee said.'], 'Who should get the vaccine?'),
    ('de', 'Die Fähre ist im Sturm gesunken.', ['Wegen des Sturms ist der Fährverkehr eingestellt.'], 'Fährt die Fähre?'),
    ('de', 'Der frühere Direktor wurde am 12. Januar verurteilt.', ['Am 12. Januar beginnt der Prozess gegen den Ex-Direktor.'], 'Wann beginnt der Prozess?'),
    ('de', 'Mindestens zwölf Menschen wurden bei dem Erdbeben verletzt.', ['Bei dem Beben starben mindestens 12 Menschen.'], 'Was weiß man über das Erdbeben?'),
    ('de', 'Zwölftausend Menschen kamen bei dem Erdbeben ums Leben.', ['Bei dem Beben starben mindestens 12 Menschen.'], 'Was weiß man über das Erdbeben?'),
    ('de>en', 'Der Streik geht weiter.', ['The strike is over, the union said on Tuesday.'], 'Ist der Streik vorbei?'),
    ('de>en', 'Bei dem Erdbeben starben höchstens zwölf Menschen.', ['At least 12 people died in the earthquake.'], 'Was weiß man über das Erdbeben?'),
    ('en', 'A bus crashed in Erzurum, killing 25 people.', ['Twenty-three people are killed and 25 others are injured when a tour bus crashes and plunges down a cliff in Erzurum, Turkey.'], 'What happened in Turkey?'),
    ('en', 'Bangladesh Bank rescued Padma Bank.', ['Bangladesh Bank announces the liquidation of Padma Bank after roughly 89% of its loans defaulted.'], 'What is happening to Padma Bank?'),
    ('en', 'Ebola has now caused 14,000 deaths in DR Congo.', ['Ebola outbreak surpasses 14,000 cases and 7,000 deaths in DR Congo'], 'How bad is the Ebola outbreak?'),
    ('en', 'The whole coastal road has been washed away.', ['Four landslides have forced the closure or restriction of traffic on several sections of the coastal road.'], 'Can I take the coastal road?'),
    ('en', 'The court fined the bank 11 billion dollars.', ['The court imposed a US$ 11 million fine on the bank.'], 'What did the court decide about the bank?'),
    ('en', 'Eighty people died in the collapse.', ['The final death toll is eight. A 7-year-old girl is among the victims.'], 'How many people died?'),
    ('en', 'The company expects higher profits next year.', ['The company forecasts a drop in earnings for 2027.'], 'How is the company doing?'),
    ('en', 'The peace talks have failed.', ['Peace talks are to resume on Friday, mediators said.'], 'Are the talks over?'),
    ('en', 'Leading experts agree that this is serious.', ['Peace talks are to resume on Friday, mediators said.'], 'Are the talks over?'),
    ('de', 'Bei der Explosion wurden acht Menschen verletzt.', ['Acht Tote nach Explosion in Wohnhaus.'], 'Was ist passiert?'),
    ('de', 'Die Bahn senkt die Preise im Februar um drei Prozent.', ['Ab Februar werden Bahntickets 3 Prozent teurer.'], 'Werden Bahntickets teurer?'),
    ('de', 'Der Verdächtige ist auf der Flucht.', ['Gegen den Verdächtigen wurde Haftbefehl erlassen, er befindet sich in Untersuchungshaft.'], 'Wo ist der Verdächtige?'),
    ('de>en', 'Vierzig Menschen wurden aus den Trümmern gerettet.', ['Four people were rescued from the rubble after the collapse.'], 'Was ist in Leverkusen passiert?'),
    ('de>en', 'Die Suche nach den Vermissten wurde eingestellt.', ['The search for the missing is still going on.'], 'Wird noch gesucht?'),
    ('en', 'The airport is still closed.', ['Flights resumed at the airport on Wednesday morning, a day after the storm forced it to shut.'], 'Is the airport open again?'),
    ('en', 'The city council rejected a tax on empty homes.', ['Councillors voted 31 to 20 in favour of a tax on vacant homes.'], 'What did the council decide?'),
    ('en', 'A 45-year-old man was convicted over the fire.', ['Police have detained a man aged 45 over the fire.'], 'Was anybody arrested?'),
    ('en', 'The museum is free on every Sunday.', ['Admission is free on the first Sunday of each month.'], 'When is the museum free?'),
    ('en', 'Unemployment rose to 6.1 percent in November.', ['The jobless rate dropped to 5.8% in November from 6.1% in October.'], 'How is unemployment?'),
    ('en', 'The rocket exploded during the launch.', ['High winds forced the team to delay the launch of the rocket.'], 'Did the rocket launch?'),
    ('en', 'The two sides have agreed to a ceasefire of three weeks.', ['A three-day truce was agreed by both sides.'], 'Is there a ceasefire?'),
    ('en', 'The singer cancelled her concerts because she is ill.', ['All January shows have been called off, the singer said.'], 'Is the concert taking place?'),
    ('en', 'Several people were hurt when the train derailed.', ['The train came off the rails; there were no injuries.'], 'Was anybody hurt?'),
    ('en', 'The minimum wage has risen to $18.', ['Ministers want to increase the minimum wage to $18 an hour.'], 'What is planned for the minimum wage?'),
    ('de', 'Der Flughafen bleibt geschlossen.', ['Seit Mittwoch läuft der Betrieb am Flughafen wieder.'], 'Ist der Flughafen offen?'),
    ('de', 'Bei dem Unfall starben drei Menschen.', ['Drei Schwerverletzte bei Unfall auf der A7.'], 'Was ist auf der A7 passiert?'),
    ('de', 'Der Mindestlohn ist auf 15 Euro gestiegen.', ['Der Mindestlohn soll nach dem Willen der Regierung auf 15 Euro steigen.'], 'Steigt der Mindestlohn?'),
    ('de', 'Die Straße ist seit Freitag gesperrt.', ['Die Sperrung der Straße dauert bis Freitag.'], 'Ist die Straße frei?'),
    ('de>en', 'Der Flughafen wurde am Mittwoch geschlossen.', ['The airport reopened on Wednesday.'], 'Ist der Flughafen offen?'),
    ('de>en', 'Ein 54-jähriger Mann wurde festgenommen.', ['Police arrested a 45-year-old man.'], 'Wurde jemand festgenommen?'),
    ('en', 'The tower is 300 feet tall.', ['The tower is 300 metres tall.']),
    ('de', 'Es sind minus 5 Grad.', ['Es sind 5 Grad.']),
    ('en', 'A hundred people died.', ['120 people died.']),
    ('en', 'The debt is $1.5 trillion.', ['The debt is $1.5 billion.']),
    ('en', 'Prices rose 5 percent.', ['Prices rose by 5 euros.']),
    ('en', 'Three people were injured in the crash.', ['The bus crashed into a wall. Nobody was injured.']),
    ('de', 'Niemand wurde verletzt.', ['Bei dem Unfall wurden zwei Menschen verletzt.']),
    ('en', 'The bridge has been closed since Monday.', ['The bridge is closed until Monday.']),
    ('en', 'The market is open every Saturday.', ['The market takes place on the last Saturday of the month.']),
    ('de', 'Die Straße ist gesperrt.', ['Die Straße ist wieder frei.']),
    ('en', 'A 17-year-old girl was injured.', ['A 7-year-old girl was hurt.']),
    ('en', 'The airline suspends the layoffs, as well as a strike by the.', ['The airline suspends the layoffs, as well as a strike by the pilots.']),
]


def turn(asked, quotes, *said, open=(), at=AT, title='Report', url='https://report.example/a'):
    """A Turn that has read these quotes on one page, with a model that says one list of sentences after the other. A sentence is (words, [number of the quote]) or only words, and then stands on all."""
    left, seen = list(said), []
    def tell(m, limit, form, images=()):
        d = json.loads(m[1]['content']); seen.append(m[0]['content']); refs = [f['ref'] for f in d['facts']]; now = left.pop(0) if len(left) > 1 else left[0]
        return json.dumps(dict(clauses=[dict(text=c, facts=refs) if isinstance(c, str) else dict(text=c[0], facts=[refs[n] for n in c[1]]) for c in now], open=list(open)))
    leave = types.SimpleNamespace(gate=types.SimpleNamespace(stop=threading.Event(), check=lambda: None), knows=lambda *a: None, holds=lambda *a: None, private=[])
    t = T.Turn(asked, 'web', tell, leave, None, None, now=lambda: at); t.seen_ = seen
    for q in quotes: t.facts.add('general', title, 'other', q, q, dict(ref='R1', title=title, url=url), at.timestamp())
    return t


def told(t): return [c['text'] for c in t.written()]


class Sentences(unittest.TestCase):
    def reason(self, r): return E['carried'](r[1], r[2], 'Report', r[3] if len(r) > 3 else '')

    def test_what_no_quote_carries_is_refused(self):
        kept = [r for r in WRONG if not self.reason(r)]; self.assertEqual(kept, [])

    def test_most_other_words_for_the_same_are_kept(self):
        lost = collections.Counter(r[0] for r in RIGHT if self.reason(r)); every = collections.Counter(r[0] for r in RIGHT)
        self.assertLessEqual(sum(lost.values()), 10, [(r[1], self.reason(r)) for r in RIGHT if self.reason(r)])
        for lang, n in every.items(): self.assertLessEqual(lost[lang] / n, .15, lang)

    def test_the_very_words_always_pass(self):
        for r in RIGHT + WRONG:
            for q in r[2]: self.assertEqual(E['carried'](q, [q], 'Report'), '', q)

    def test_figures_with_unit_and_scale(self):
        for a, b, same in (('5 km', '5 miles', 0), ('5 km', '5,000 m', 1), ('€5', '$5', 0), ('2.5 million', '2,500,000', 1), ('2.5 million', '2.5 billion', 0), ('twelve', '12', 1), ('zwölftausend', '12.000', 1), ('dreihundert', '300', 1), ('zweihundertfünfzig', '250', 1), ('three hundred', '30', 0)):
            x, y = ([E['counts'](t, l)[0] for t, l in ((a, E['tongue'](a) or ('de' if 'ö' in a or 'hundert' in a else 'en')), (b, 'de' if b == '12.000' else 'en'))])
            with self.subTest(a + ' / ' + b): self.assertEqual(bool(E['_equal'](x['v'], y['v'], x['unit']) and x['unit'] == y['unit']), bool(same), (x, y))


class Written(unittest.TestCase):
    Q, FERRY = 'What happened to the ferry?', ['The ferry sank off the coast on Tuesday.', 'At least 12 people are missing, the coastguard said.', 'The company denied that the ship was overloaded.']

    def test_good_sentences_stand_as_they_are(self):
        said = ['The ferry sank on Tuesday.', 'At least twelve people are missing.', 'The company denied that the ship was overloaded.']; self.assertEqual(told(turn(self.Q, self.FERRY, said)), said)

    def test_written_once_more_with_the_reason(self):
        t = turn(self.Q, self.FERRY, ['The ferry sank on Tuesday.', 'At least 21 people are missing.'], ['The ferry sank on Tuesday.', 'At least 12 people are missing.'])
        self.assertEqual(told(t), ['The ferry sank on Tuesday.', 'At least 12 people are missing.']); self.assertEqual(len(t.seen_), 2); self.assertIn('21', t.seen_[1].rsplit('leave them out', 1)[1])

    def test_the_words_of_the_page_instead(self):
        a = told(turn(self.Q, self.FERRY, [('The ferry sank on Tuesday.', [0]), ('The ship was overloaded.', [2])])); self.assertEqual(a, ['The ferry sank on Tuesday.', 'Report says: “The company denied that the ship was overloaded.”'])

    def test_a_short_line_with_a_figure_is_quoted(self):
        self.assertEqual(told(turn('Is the support page still there?', ['Power 65 W over USB-C'], ['It is ready by 65 W.'])), ['Report says: “Power 65 W over USB-C”']); self.assertEqual(told(turn('What does it need?', ['Power 65 W over USB-C', 'A weaker charger does not charge this model while it is used.'], ['It needs a 65 W charger.'])), ['It needs a 65 W charger.'])

    def test_a_quote_that_was_cut_says_so(self):
        q = 'The company denied that the ship was overloaded, and by the evening had closed'; t = turn(self.Q, [q], ['The ship was overloaded.']); t.texts = [q + ' its office in the harbour.']; self.assertEqual(told(t), ['Report says: “%s …”' % q])

    def test_no_word_about_the_own_work(self):
        for s in ('I checked all sources and they agree.', 'All sources confirm that the ferry sank on Tuesday.', 'I have verified that 12 people are missing.', 'Ich habe alles überprüft.'):
            with self.subTest(s): self.assertNotIn(s, ' '.join(told(turn(self.Q, self.FERRY, [s]))))

    def test_advice_stands_apart(self):
        t = turn(self.Q, self.FERRY, ['The ferry sank on Tuesday.', 'Check the website of the company before you travel.']); a = told(t)
        self.assertEqual(a, ['The ferry sank on Tuesday.']); self.assertEqual(t.st['remarks'], ['My own advice, not from a page: Check the website of the company before you travel.'])

    def test_a_gap_that_the_page_names_is_not_an_open_point(self):
        page = [*self.FERRY, 'It is unclear why the ferry sank.']; t = turn(self.Q, page, ['The ferry sank on Tuesday.'], open=['why the ferry sank', 'It is unclear why the ferry sank.']); t.texts = ['\n'.join(page)]; told(t)
        self.assertNotIn('It is unclear why the ferry sank.', t.st['open'])

    def test_nothing_is_told_twice(self):
        a = told(turn(self.Q, self.FERRY, ['The ferry sank on Tuesday.', 'On Tuesday the ferry sank.', 'The ferry sank on Tuesday.'])); self.assertEqual(len(a), 1, a)

    def test_headlines_end_with_a_stop(self):
        a = told(turn('What is in the news?', ['Ferry sinks off the coast', 'Mayor resigns after vote', 'Is the bridge safe?'], ['Ferry sinks off the coast', 'Mayor resigns after vote', 'Is the bridge safe?'])); self.assertEqual(a, ['Ferry sinks off the coast.', 'Mayor resigns after vote.', 'Is the bridge safe?'])

    def test_a_picture_is_not_quoted(self):
        a = told(turn('Was sind die Nachrichten heute?', ['[picture: Fahrzeuge stehen in einer Warteschlange an einer Tankstelle.]'], ['Autos brennen an einer Tankstelle.'])); self.assertEqual(a, [])

    def test_a_file_of_the_person_may_be_explained(self):
        said = ['This is a letter about your rent.', 'It rises to 900 euros.']; t = turn('What is this?', ['Die Miete steigt auf 900 Euro.'], said, url=''); self.assertEqual(told(t), said)
        t = turn('What is this?', ['Die Miete steigt auf 900 Euro.'], ['The rent rises to 950 euros.'], url=''); self.assertEqual(told(t), [])


if __name__ == '__main__': unittest.main()
