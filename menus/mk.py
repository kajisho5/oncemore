import json,os,subprocess,sys
R='/tmp/claude-0/s/917731324191/scratchpad/pv4/menus'; F=lambda n:f'{R}/fonts/{n}.ttf'; M=lambda n:f'{R}/media/{n}.png'
def T(s,x,y,z,f,c='#FFFFFF',**k): return dict(text=s,x=x,y=y,size=z,font=F(f),color=c,**k)
def Bt(i,s,x,y,z,f,c='#FFFFFF',act='playall',**k): return dict(id=i,label=s,x=x,y=y,size=z,font=F(f),color=c,action=act,**k)
def sh(x,y,w,h,c): return dict(x=x,y=y,w=w,h=h,color=c)
SH=dict(shadow='#00000099',shadow_offset=2)
menus=[
 # ballet: a programme in fine serif
 dict(id='m0',background=M('ballet'),background_adjust=dict(brightness=-0.10),highlight_color='#F6D9A8',highlight_style='underline',
  shapes=[sh(0,0,720,480,'#0A0E2A66'),sh(0,386,720,94,'#0A0E2AB0'),sh(60,386,600,1,'#F6D9A8AA')],
  texts=[T('Swan\nLake',52,96,112,'Corm','#FFF6E6',line_spacing=-30,**SH),T('WINTER  GALA  2026',58,300,15,'ArcM','#F6D9A8',letter_spacing=4)],
  buttons=[Bt('a','Play',60,414,30,'Corm','#FFF6E6'),Bt('b','Act one',170,414,30,'Corm','#FFF6E6'),Bt('c','Act two',312,414,30,'Corm','#FFF6E6'),Bt('d','Curtain call',456,414,30,'Corm','#FFF6E6')]),
 # concert: a wall of letters
 dict(id='m1',background=M('concert'),background_adjust=dict(brightness=-0.06),highlight_color='#FF4FA0',highlight_style='shape',
  shapes=[sh(0,0,720,480,'#12041A55'),sh(0,392,720,88,'#12041AD0')],
  texts=[T('LIVE',34,62,196,'ArcX','#FFFFFF',letter_spacing=-6,shadow='#FF4FA0AA',shadow_offset=5),T('ONE NIGHT AT THE ARENA',46,34,22,'ArcX','#FFD0E6',letter_spacing=2)],
  buttons=[Bt('a','PLAY SHOW',44,418,25,'ArcX'),Bt('b','SONGS',272,418,25,'ArcX'),Bt('c','ENCORE',408,418,25,'ArcX'),Bt('d','AUDIO',566,418,25,'ArcX')]),
 # the fair by candle light
 dict(id='m2',background=M('candles'),background_adjust=dict(brightness=-0.12),highlight_color='#FFD27A',highlight_style='underline',
  shapes=[sh(0,0,316,480,'#200A02B8'),sh(316,0,2,480,'#FFD27A99')],
  texts=[T('Winter\nfair',44,60,84,'Frau','#FFE9C6',line_spacing=-14),T('December 2026',48,238,18,'ArcM','#FFD27A',letter_spacing=1)],
  buttons=[Bt('a','Play the film',48,300,27,'Frau','#FFE9C6'),Bt('b','Chapters',48,344,27,'Frau','#FFE9C6'),Bt('c','Photos',48,388,27,'Frau','#FFE9C6')]),
 # above the clouds: almost nothing
 dict(id='m3',background=M('hills'),highlight_color='#FFC58A',highlight_style='underline',
  texts=[T('ABOVE THE CLOUDS',58,196,60,'Ital','#16233F',letter_spacing=6),T('a film in four parts',62,270,20,'PlayI','#16233FDD')],
  buttons=[Bt('a','Watch',62,404,24,'Play','#FFFFFF',**SH),Bt('b','North',214,404,24,'Play','#FFFFFF',**SH),Bt('c','South',366,404,24,'Play','#FFFFFF',**SH),Bt('d','Making of',518,404,24,'Play','#FFFFFF',**SH)]),
 # the town at night
 dict(id='m4',background=M('city'),background_adjust=dict(brightness=-0.05),highlight_color='#00E0FF',highlight_style='frame',
  shapes=[sh(0,0,720,480,'#05060C33'),sh(404,64,276,352,'#05060CCC'),sh(404,64,4,352,'#FF8A2A')],
  texts=[T('NIGHT\nDRIVE',428,92,60,'Syne','#FFFFFF',line_spacing=-8),T('EPISODE 01',432,240,16,'ArcM','#FFB070',letter_spacing=4)],
  buttons=[Bt('a','Play',432,284,26,'Syne'),Bt('b','Scenes',432,324,26,'Syne'),Bt('c','Subtitles',432,364,26,'Syne')]),
 # the sea
 dict(id='m5',background=M('sea'),background_adjust=dict(brightness=-0.04),highlight_color='#FFE08A',highlight_style='underline',
  shapes=[sh(0,372,720,108,'#1A0B2CA0')],
  texts=[T('Our summer',52,74,118,'Vibes','#FFFFFF',shadow='#4A1A4A88',shadow_offset=3),T('SEVEN DAYS BY THE SEA',64,232,18,'ArcM','#FFE9C0',letter_spacing=5)],
  buttons=[Bt('a','Play all',64,404,27,'Play'),Bt('b','Day one',222,404,27,'Play'),Bt('c','Sunset',384,404,27,'Play'),Bt('d','Home',540,404,27,'Play')]),
 # ballet again, another way
 dict(id='m6',background=M('ballet'),background_adjust=dict(brightness=0.02),highlight_color='#FFFFFF',highlight_style='frame',
  shapes=[sh(0,0,720,480,'#7A0A1255'),sh(0,288,720,96,'#7A0A12E6')],
  texts=[T('THE NUTCRACKER',46,300,66,'Play','#FFF3E0',letter_spacing=2)],
  buttons=[Bt('a','PLAY',60,412,22,'ArcM','#FFF3E0',letter_spacing=3),Bt('b','ACT ONE',188,412,22,'ArcM','#FFF3E0',letter_spacing=3),Bt('c','ACT TWO',358,412,22,'ArcM','#FFF3E0',letter_spacing=3),Bt('d','CAST',540,412,22,'ArcM','#FFF3E0',letter_spacing=3)]),
 # concert again, as a list of songs
 dict(id='m7',background=M('concert'),background_adjust=dict(brightness=-0.10),highlight_color='#FFD400',highlight_style='shape',
  shapes=[sh(0,0,720,480,'#0A021444'),sh(0,0,300,480,'#0A0214D8')],
  texts=[T('SONGS',36,40,92,'Bebas','#FFD400',letter_spacing=3)],
  buttons=[Bt(f's{i}',f'{i+1:02d}  {n}',40,150+i*46,33,'Bebas','#FFFFFF',letter_spacing=1) for i,n in enumerate(['OPENING','GLASS HOUSE','SLOW FIRE','RUNAWAY','NORTHERN SKY','ENCORE'])]),
]
p=dict(version=1,disc=dict(label='LOOKS',standard='NTSC',aspect='16:9',target='DVD5',format='bluray',first_play='menu:m0',font=F('ArcM')),titles=[dict(id='t1',name='Film',source='media/film.mp4',chapters=[0],audio=dict(codec='ac3',bitrate='192k'),end_action='menu:m0')],menus=menus)
json.dump(p,open(R+'/p/project.oncemore.json','w'),indent=1)
