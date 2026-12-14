import test from 'node:test'
import assert from 'node:assert/strict'
import {mailSign} from '../mail_lens/static/art.mjs'
import {postcard} from '../mail_lens/static/stamp.mjs'
import {newStory,wrapped} from '../mail_lens/static/wrapped.mjs'

test('На марке, в билете и на ночной открытке есть локальный знак Почты и подпись проекта',()=>{
  for(const portrait of [false,true])for(const design of [0,1,2]){
    const svg=postcard({year:'2026',stats:{received:21},series:[2,19]},portrait,design)
    assert.ok(svg.includes(mailSign))
    assert.doesNotMatch(svg,/Неофициальный проект/)
    assert.match(svg,/Разбор почты · 2026/)
    assert.doesNotMatch(svg,/<image|href=|<script|<style|<foreignObject/)
    assert.equal(svg.split(mailSign).length-1,design===0?2:1)
  }
})

test('Подписи согласуются с числом и без соседних показателей сохраняют единицы измерения',()=>{
  for(const [key,value,label] of [
    ['activeDays',21,'день с письмами'],
    ['cities',2,'города'],
    ['routes',11,'маршрутов'],
    ['nights',22,'ночи в отелях'],
    ['tickets',114,'событий'],
    ['genres',31,'жанр'],
    ['orders',19,'заказов'],
    ['hours',41,'час в такси'],
    ['distance',9,'км на такси'],
    ['rides',2,'поездки на такси'],
  ]){
    for(const design of [0,1,2]){
      const svg=postcard({stats:{[key]:value}},false,design)
      assert.ok(svg.includes('>'+label+'</text>'),label)
    }
  }
})

test('Числа из разных тем нельзя принять за время или километры в такси',()=>{
  for(const design of [0,1,2]){
    const svg=postcard({stats:{received:591,cities:8,hours:3,distance:56}},true,design)
    assert.match(svg,/час(а|ы) в такси/i)
    assert.match(svg,/км на такси/i)
  }
})

test('Скринридер озвучивает только выбранные факты на активной открытке',()=>{
  const data={mail:{received:13579,sent:242},slides:['stamp']}
  const state={...newStory(),selected:['sent']}
  const html=wrapped(data,state)
  assert.equal((html.match(/aria-description=/g)||[]).length,1)
  assert.match(html,/aria-description="Отправлено писем 242"/)
  assert.doesNotMatch(html,/13579|Получено писем|График входящих по месяцам/)
  assert.doesNotMatch(wrapped(data,{...state,selected:[]}),/aria-description=/)
})
