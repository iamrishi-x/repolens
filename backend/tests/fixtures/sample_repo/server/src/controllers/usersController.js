const userService = require('../services/userService')

async function list(req, res) { res.json(await userService.listUsers()) }
async function create(req, res) { res.json(await userService.createUser(req.body)) }

module.exports = { list, create }
