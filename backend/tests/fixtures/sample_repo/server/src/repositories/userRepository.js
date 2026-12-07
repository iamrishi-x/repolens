const { Pool } = require('pg')
const pool = new Pool()

async function findAll() { return (await pool.query('select * from users')).rows }
async function insert(user) { return (await pool.query('insert into users(name) values($1) returning *', [user.name])).rows[0] }

module.exports = { findAll, insert }
